"""SQL post-processing: fix common LLM-generated syntax errors."""

import re
from loguru import logger


def fix_sql_syntax(sql: str) -> str:
    """Fix common SQL syntax errors from LLM generation.

    Fixes:
    1. GROUP BY CASE ... without END before ORDER BY
    2. Redundant IS NOT NULL when followed by comparison
    3. Duplicate columns in GROUP BY
    """
    if not sql or not sql.strip():
        return sql

    original = sql

    # Fix 1: GROUP BY CASE ... missing END before ORDER BY
    # Pattern: GROUP BY CASE ... ELSE ... , followed by more GROUP BY items,
    #          then ORDER BY appears inside the GROUP BY block
    sql = _fix_group_by_case_end(sql)

    # Fix 2: Remove redundant IS NOT NULL before comparison
    # e.g., "field IS NOT NULL AND field > 2" → "field > 2"
    sql = _fix_redundant_is_not_null(sql)

    # Fix 3: Remove duplicate GROUP BY columns
    sql = _fix_duplicate_group_by(sql)

    if sql != original:
        logger.debug(f"[SQLPostProcess] SQL was modified by post-processing")

    return sql


def _fix_group_by_case_end(sql: str) -> str:
    """Fix GROUP BY CASE ... missing END before ORDER BY.

    Detects pattern where CASE expression in GROUP BY is not properly closed,
    and ORDER BY clause appears inside the GROUP BY block.
    """
    # Look for GROUP BY followed by CASE ... without END
    # Strategy: find GROUP BY, then scan for CASE, check if END exists before ORDER BY
    lines = sql.split('\n')
    result_lines = []
    i = 0
    in_group_by = False
    group_by_start = -1
    case_depth = 0
    found_end = False
    order_by_in_group = -1

    while i < len(lines):
        line = lines[i].strip()
        upper = line.upper()

        # Detect GROUP BY start
        if re.match(r'\bGROUP\s+BY\b', upper, re.IGNORECASE):
            in_group_by = True
            group_by_start = len(result_lines)
            case_depth = 0
            found_end = False
            order_by_in_group = -1
            result_lines.append(lines[i])
            i += 1
            continue

        if in_group_by:
            # Count CASE/END
            case_count = len(re.findall(r'\bCASE\b', upper))
            end_count = len(re.findall(r'\bEND\b', upper))
            case_depth += case_count - end_count
            if end_count > 0:
                found_end = True

            # Check if ORDER BY appears inside GROUP BY (bug)
            if re.match(r'\bORDER\s+BY\b', upper, re.IGNORECASE):
                order_by_in_group = len(result_lines)
                # This ORDER BY is inside GROUP BY - need to fix
                # Close the CASE with END first, then start ORDER BY
                if case_depth > 0 and not found_end:
                    # Insert END before ORDER BY
                    # Find the last non-empty line before ORDER BY
                    insert_idx = len(result_lines)
                    # Walk back to find where to insert END
                    result_lines.append(lines[i])
                    i += 1
                    continue

            # Check if we've left GROUP BY (next major clause)
            if re.match(r'\b(ORDER|LIMIT|HAVING|UNION|FROM|WHERE)\b', upper, re.IGNORECASE):
                if not re.match(r'\bORDER\s+BY\b', upper, re.IGNORECASE):
                    in_group_by = False
                    result_lines.append(lines[i])
                    i += 1
                    continue

        result_lines.append(lines[i])
        i += 1

    # Now apply the fix if ORDER BY was found inside GROUP BY
    if order_by_in_group >= 0 and group_by_start >= 0:
        # Rebuild: split at the ORDER BY inside GROUP BY
        # Close CASE with END, add comma, then proper ORDER BY
        fixed_lines = []
        in_gb = False
        case_open = False
        order_inserted = False
        gb_ended = False

        for idx, line in enumerate(lines):
            stripped = line.strip()
            upper = stripped.upper()

            if re.match(r'\bGROUP\s+BY\b', upper, re.IGNORECASE):
                in_gb = True
                fixed_lines.append(line)
                continue

            if in_gb and not gb_ended:
                if re.match(r'\bORDER\s+BY\b', upper, re.IGNORECASE):
                    # Found ORDER BY inside GROUP BY - fix it
                    # Add END to close the CASE if needed
                    if case_open:
                        # Insert END on previous line's context
                        # Walk back to find the CASE expression
                        fixed_lines.append('    END,')
                        case_open = False
                    # Now start ORDER BY as a new clause
                    gb_ended = True
                    fixed_lines.append(line)
                    continue

                # Track CASE
                if re.search(r'\bCASE\b', upper):
                    case_open = True
                if re.search(r'\bEND\b', upper):
                    case_open = False

                fixed_lines.append(line)
                continue

            fixed_lines.append(line)

        return '\n'.join(fixed_lines)

    return sql


def _fix_redundant_is_not_null(sql: str) -> str:
    """Remove redundant IS NOT NULL before comparison operators.

    e.g., "field IS NOT NULL AND field > 2" → "field > 2"
    e.g., "(field IS NOT NULL AND field > 2)" → "(field > 2)"
    """
    # Pattern: (expr IS NOT NULL AND expr > val) → (expr > val)
    # Also: expr IS NOT NULL AND expr > val → expr > val
    pattern = r'(\b\w+(?:\.\w+)?)\s+IS\s+NOT\s+NULL\s+AND\s+\1\s*(>|>=|<|<=|=|!=|<>)\s*'
    sql = re.sub(pattern, r'\1 \2 ', sql, flags=re.IGNORECASE)

    # Pattern with parentheses: (field IS NOT NULL AND field > val)
    pattern2 = r'\(\s*(\w+(?:\.\w+)?)\s+IS\s+NOT\s+NULL\s+AND\s+\1\s*(>|>=|<|<=|=|!=|<>)\s*'
    sql = re.sub(pattern2, r'(\1 \2 ', sql, flags=re.IGNORECASE)

    return sql


def _fix_duplicate_group_by(sql: str) -> str:
    """Remove duplicate columns in GROUP BY clause."""
    # Find GROUP BY clause
    match = re.search(r'\bGROUP\s+BY\b', sql, re.IGNORECASE)
    if not match:
        return sql

    start = match.end()
    # Find end of GROUP BY (next major clause)
    end_match = re.search(r'\b(ORDER|LIMIT|HAVING|UNION)\b', sql[start:], re.IGNORECASE)
    end = start + end_match.start() if end_match else len(sql)

    group_by_body = sql[start:end]
    # Split by commas, handling nested parentheses
    items = _split_group_by_items(group_by_body)

    # Deduplicate while preserving order
    seen = set()
    unique_items = []
    for item in items:
        normalized = ' '.join(item.split()).strip()
        if normalized and normalized not in seen:
            seen.add(normalized)
            unique_items.append(item)

    if len(unique_items) < len(items):
        new_body = ', '.join(unique_items)
        sql = sql[:start] + ' ' + new_body + ' ' + sql[end:]

    return sql


def _split_group_by_items(body: str) -> list[str]:
    """Split GROUP BY body by commas, respecting parentheses."""
    items = []
    current = ''
    depth = 0
    for ch in body:
        if ch == '(':
            depth += 1
            current += ch
        elif ch == ')':
            depth -= 1
            current += ch
        elif ch == ',' and depth == 0:
            if current.strip():
                items.append(current.strip())
            current = ''
        else:
            current += ch
    if current.strip():
        items.append(current.strip())
    return items
