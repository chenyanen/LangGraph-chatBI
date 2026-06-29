"""SQL 模板对管理服务：本地存储、CRUD、导入导出。"""

import re
from pathlib import Path

import yaml
from loguru import logger

PROJECT_ROOT = Path(__file__).parent.parent.parent
SQL_PAIRS_DIR = PROJECT_ROOT / "data" / "sql_pairs"


class SqlPairService:
    """SQL 模板对的增删改查服务。"""

    def __init__(self):
        SQL_PAIRS_DIR.mkdir(parents=True, exist_ok=True)

    def list_files(self) -> list[str]:
        """列出所有模板文件名。"""
        if not SQL_PAIRS_DIR.exists():
            return []
        return sorted(f.name for f in SQL_PAIRS_DIR.iterdir()
                      if f.is_file() and f.suffix in (".yaml", ".yml"))

    def load_all(self) -> list[dict]:
        """加载所有 YAML 文件中的模板对，返回扁平列表。"""
        pairs = []
        for filename in self.list_files():
            file_pairs = self._load_file(filename)
            for i, p in enumerate(file_pairs):
                p["_file"] = filename
                p["_index"] = i
            pairs.extend(file_pairs)
        return pairs

    def _load_file(self, filename: str) -> list[dict]:
        """加载单个 YAML 文件。"""
        path = SQL_PAIRS_DIR / filename
        if not path.exists():
            return []
        try:
            data = yaml.safe_load(path.read_text(encoding="utf-8"))
            if isinstance(data, list):
                return [p for p in data if isinstance(p, dict) and "question" in p and "template_sql" in p]
            return []
        except Exception as e:
            logger.error(f"[SqlPairService] Failed to load {filename}: {e}")
            return []

    def _save_file(self, filename: str, pairs: list[dict]):
        """保存模板对列表到 YAML 文件。"""
        path = SQL_PAIRS_DIR / filename
        clean_pairs = [{"question": p["question"], "template_sql": p["template_sql"]} for p in pairs]
        path.write_text(yaml.dump(clean_pairs, allow_unicode=True, default_flow_style=False, sort_keys=False),
                        encoding="utf-8")
        logger.info(f"[SqlPairService] Saved {len(clean_pairs)} pairs to {filename}")

    def save_pair(self, filename: str, pair: dict):
        """追加一个模板对到指定文件。"""
        pairs = self._load_file(filename)
        pairs.append({"question": pair["question"], "template_sql": pair["template_sql"]})
        self._save_file(filename, pairs)

    def update_pair(self, filename: str, index: int, pair: dict):
        """更新指定文件中的指定模板对。"""
        pairs = self._load_file(filename)
        if 0 <= index < len(pairs):
            pairs[index] = {"question": pair["question"], "template_sql": pair["template_sql"]}
            self._save_file(filename, pairs)
        else:
            raise IndexError(f"Index {index} out of range (0-{len(pairs) - 1})")

    def delete_pair(self, filename: str, index: int):
        """删除指定文件中的指定模板对。"""
        pairs = self._load_file(filename)
        if 0 <= index < len(pairs):
            pairs.pop(index)
            if pairs:
                self._save_file(filename, pairs)
            else:
                (SQL_PAIRS_DIR / filename).unlink(missing_ok=True)
        else:
            raise IndexError(f"Index {index} out of range (0-{len(pairs) - 1})")

    def batch_delete_pairs(self, items: list[dict]) -> int:
        """批量删除模板对。items 为 [{filename, index}, ...]，按文件分组后从大到小删除避免索引偏移。"""
        from collections import defaultdict
        groups: dict[str, list[int]] = defaultdict(list)
        for item in items:
            groups[item["filename"]].append(item["index"])
        deleted = 0
        for filename, indices in groups.items():
            pairs = self._load_file(filename)
            for idx in sorted(indices, reverse=True):
                if 0 <= idx < len(pairs):
                    pairs.pop(idx)
                    deleted += 1
            if pairs:
                self._save_file(filename, pairs)
            else:
                (SQL_PAIRS_DIR / filename).unlink(missing_ok=True)
        return deleted

    def import_yaml(self, content: str, filename: str = "imported.yaml"):
        """导入 YAML 内容到指定文件。"""
        data = yaml.safe_load(content)
        if not isinstance(data, list):
            raise ValueError("YAML 内容必须是列表格式")
        valid_pairs = []
        for item in data:
            if isinstance(item, dict) and "question" in item and "template_sql" in item:
                valid_pairs.append({"question": item["question"], "template_sql": item["template_sql"]})
        if not valid_pairs:
            raise ValueError("未找到有效的模板对（需要 question 和 template_sql 字段）")
        self._save_file(filename, valid_pairs)
        return len(valid_pairs)

    def export_yaml(self) -> str:
        """导出所有模板对为 YAML 字符串。"""
        pairs = self.load_all()
        clean_pairs = [{"question": p["question"], "template_sql": p["template_sql"]} for p in pairs]
        return yaml.dump(clean_pairs, allow_unicode=True, default_flow_style=False, sort_keys=False)

    def extract_tables_from_sql(self, sql: str) -> list[str]:
        """从 SQL 中正则提取表名。"""
        tables = set()
        # FROM table / JOIN table
        for m in re.finditer(r'(?:FROM|JOIN)\s+(\w+)', sql, re.IGNORECASE):
            tables.add(m.group(1))
        return sorted(tables)

    def extract_columns_from_sql(self, sql: str) -> list[str]:
        """从 SQL 中正则提取字段名（粗略提取）。"""
        columns = set()
        # {placeholder} 中的名称
        for m in re.finditer(r'\{(\w+)\}', sql):
            columns.add(m.group(1))
        # WHERE/AND/ON 子句中的字段名
        for m in re.finditer(r'(?:WHERE|AND|ON|OR)\s+(\w+)\s*[=<>!]', sql, re.IGNORECASE):
            columns.add(m.group(1))
        # ORDER BY / GROUP BY 字段
        for m in re.finditer(r'(?:ORDER|GROUP)\s+BY\s+(\w+)', sql, re.IGNORECASE):
            columns.add(m.group(1))
        return sorted(columns)


# 全局单例
_sql_pair_service: SqlPairService | None = None


def get_sql_pair_service() -> SqlPairService:
    """获取 SQL 模板对服务单例。"""
    global _sql_pair_service
    if _sql_pair_service is None:
        _sql_pair_service = SqlPairService()
    return _sql_pair_service
