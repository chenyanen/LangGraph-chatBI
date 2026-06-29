import operator
from pydantic import BaseModel, Field
from typing import Annotated, Optional
from enum import Enum


class BusinessType(str, Enum):
    MONITORING = "monitoring"      # 监测业务
    PREDICTION = "prediction"      # 预测业务
    DEICING = "deicing"            # 融冰业务
    MANUAL = "manual"              # 人工填报业务


class QueryIntent(str, Enum):
    ICE_SCENE = "ice_scene"        # 属于防冰场景
    NOT_ICE = "not_ice"            # 不属于防冰场景


class ShowType(str, Enum):
    TABLE = "1"       # 表格
    LINE = "2"        # 折线图
    PIE = "3"         # 饼状图
    BAR = "4"         # 柱状图


class NEREntity(BaseModel):
    word: str
    type: str
    confidence: Optional[float] = None
    start: Optional[int] = None
    end: Optional[int] = None


class TimeEntity(BaseModel):
    word: str
    type: str  # start_date or end_date


class QueryRewriteResult(BaseModel):
    if_related: str | int = Field(description="0 or 1, whether the question is related to history")
    query_rewrite: str = Field(description="rewritten query")


class IntentClassifierResult(BaseModel):
    class_id: str | int = Field(description="classification id: 1=monitoring, 2=prediction, 3=manual, 4=deicing, 5=unrelated")
    reason: str = Field(default="", description="reasoning for the classification")


class SubQueryResult(BaseModel):
    reasons: str = Field(description="reasoning for decomposition decision")
    sub_query: list[str] = Field(description="sub-queries or original query as a list")


class TimeExtractionResult(BaseModel):
    ner: list[TimeEntity] = Field(description="extracted time entities")


class SQLGenerationResult(BaseModel):
    sql: str = Field(description="generated SQL statement")
    confidence: float = Field(default=0.9, description="confidence score")


class SQLRetryResult(BaseModel):
    sql: str = Field(description="regenerated SQL statement")


class ShowData(BaseModel):
    title: str
    data: list[list[str]] | str
    table_header: Optional[list[str]] = None
    x: Optional[str] = None


class SubQueryShowDetail(BaseModel):
    show_type: str = Field(description="1=table, 2=line, 3=pie, 4=bar")
    show_data: ShowData


class SummaryResult(BaseModel):
    sub_query_show_detail: list[SubQueryShowDetail]
    summary: str = Field(description="brief summary of the data")


class SubQueryResultItem(BaseModel):
    """Result of processing a single sub-query."""
    sub_query: str = ""
    generated_sql: str = ""
    query_results: list[dict] = []
    table_headers: list[str] = []
    error: str = ""


class QueryState(BaseModel):
    """Main state object that flows through the LangGraph workflow."""
    # Input
    query: str = ""
    session_id: str = ""
    pipeline_mode: str = "full"  # "full" or "sql_only"

    # Session history (Redis)
    conversation_history: list[dict] = []

    # Query rewrite
    rewritten_query: str = ""
    is_related: str | int = "1"

    # Intent & classification
    intent: QueryIntent = QueryIntent.ICE_SCENE
    business_type: Optional[BusinessType] = None

    # Entity extraction
    entities: list[NEREntity] = []
    template_query: str = ""

    # Sub-query decomposition
    sub_queries: list[str] = []
    decomposition_reason: str = ""

    # SQL template assembly
    sql_assembled: bool = False

    # Knowledge retrieval
    sql_pairs: list[dict] = []
    ddls: list[str] = []
    docs: list[str] = []
    ddl_relations: str = ""
    header_info: list[dict] = []
    fixed_sql_info: list[dict] = []

    # SQL generation
    generated_sql: str = ""
    sql_confidence: float = 0.0

    # SQL execution
    query_results: list[dict] = []
    table_headers: list[str] = []

    # Sub-query parallel results (Annotated with add reducer for Send API fan-out)
    sub_query_results: Annotated[list[SubQueryResultItem], operator.add] = []
    sub_query_idx: int = 0  # Used by Send API for parallel processing

    # SQL retry
    retry_count: int = 1
    error_sql: str = ""
    error_msg: str = ""

    # Summary & chart
    summary: str = ""
    show_details: list[dict] = []

    # Rendered output
    rendered_output: str = ""
    chart_configs: list[dict] = []

    # Error handling
    error: str = ""
    is_finalized: bool = False
