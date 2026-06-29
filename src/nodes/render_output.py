from loguru import logger

from src.models.schemas import QueryState


def _render_markdown_table(title: str, data: list, headers: list[str] | None) -> str:
    """Render data as a markdown table."""
    if not data:
        return f"**{title}**\n\n暂无数据"

    lines = [f"**{title}**\n"]

    if headers:
        lines.append("| " + " | ".join(str(h) for h in headers) + " |")
        lines.append("| " + " | ".join("---" for _ in headers) + " |")

    for row in data:
        if isinstance(row, list):
            lines.append("| " + " | ".join(str(v) for v in row) + " |")
        elif isinstance(row, dict):
            lines.append("| " + " | ".join(str(v) for v in row.values()) + " |")

    return "\n".join(lines)


def _build_echarts_config(show_type: str, title: str, data: str, x: str) -> dict:
    """Build echarts JSON configuration from show_data."""
    chart_type_map = {"2": "line", "3": "pie", "4": "bar"}
    chart_type = chart_type_map.get(show_type, "bar")

    data_values = [v.strip() for v in data.split(";") if v.strip()] if isinstance(data, str) else []
    x_labels = [v.strip() for v in x.split(";") if v.strip()] if isinstance(x, str) else []

    if chart_type == "pie":
        series_data = []
        for i, val in enumerate(data_values):
            name = x_labels[i] if i < len(x_labels) else f"item{i}"
            try:
                series_data.append({"name": name, "value": float(val)})
            except ValueError:
                series_data.append({"name": name, "value": val})

        return {
            "title": {"text": title, "left": "center"},
            "tooltip": {"trigger": "item"},
            "series": [{"type": "pie", "data": series_data, "radius": "50%"}],
        }
    else:
        numeric_data = []
        for v in data_values:
            try:
                numeric_data.append(float(v))
            except ValueError:
                numeric_data.append(v)

        return {
            "title": {"text": title},
            "tooltip": {"trigger": "axis"},
            "xAxis": {"type": "category", "data": x_labels},
            "yAxis": {"type": "value"},
            "series": [{"type": chart_type, "data": numeric_data}],
        }


def render_output_node(state: QueryState) -> dict:
    """Render show_details into markdown tables and echarts configs."""
    logger.info(f"[RenderOutput] Rendering {len(state.show_details)} show details")

    rendered_parts = []
    chart_configs = []

    for detail in state.show_details:
        show_type = str(detail.get("show_type", "1"))
        show_data = detail.get("show_data", {})
        title = show_data.get("title", "")
        data = show_data.get("data", "")
        table_header = show_data.get("table_header")
        x = show_data.get("x", "")

        if show_type == "1":
            # Table → markdown
            if isinstance(data, str):
                try:
                    import json
                    data = json.loads(data)
                except (json.JSONDecodeError, TypeError):
                    data = [[data]]

            md = _render_markdown_table(title, data, table_header)
            rendered_parts.append(md)
        else:
            # Chart → echarts config
            config = _build_echarts_config(show_type, title, data, x)
            chart_configs.append(config)
            rendered_parts.append(f"**{title}**\n\n[图表类型: {show_type}]")

    # Combine all parts with summary
    output_parts = rendered_parts + ["", "---", "", f"**总结：**{state.summary}"]
    rendered_output = "\n\n".join(output_parts)

    logger.info(f"[RenderOutput] Rendered {len(rendered_parts)} parts, {len(chart_configs)} charts")
    return {
        "rendered_output": rendered_output,
        "chart_configs": chart_configs,
    }
