from datetime import datetime
from loguru import logger

from src.models.schemas import QueryState, IntentClassifierResult, BusinessType, QueryIntent
from src.services.llm_service import get_llm_node


# Mapping from YAML class_id to business_type
CLASS_ID_TO_BUSINESS_TYPE = {
    "1": BusinessType.MONITORING,   # 防冰监测业务
    "2": BusinessType.PREDICTION,   # 防冰预测业务
    "3": BusinessType.MANUAL,       # 人工观冰业务
    "4": BusinessType.DEICING,      # 防冰融冰业务
}


def intent_classifier_node(state: QueryState) -> dict:
    """Classify the user query into business type or reject as unrelated."""
    logger.info(f"[IntentClassifier] Input query: {state.rewritten_query}")

    chain = get_llm_node(
        prompt_file="intent_classifier.txt",
        user_template_file="intent_classifier_user.txt",
        response_model=IntentClassifierResult,
        temperature=0.7,
    )

    try:
        result = chain.invoke({
            "query": state.rewritten_query,
            "current_date": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        })
        logger.info(f"[IntentClassifier] Result: {result}")

        class_id = str(result.get("class_id", "5"))
        reason = result.get("reason", "")

        if class_id == "5":
            # 其它闲聊 → not ice scene
            logger.info(f"[IntentClassifier] Unrelated query: {reason}")
            return {
                "intent": QueryIntent.NOT_ICE,
                "business_type": None,
            }

        business_type = CLASS_ID_TO_BUSINESS_TYPE.get(class_id)
        if business_type is None:
            logger.warning(f"[IntentClassifier] Unknown class_id: {class_id}, treating as unrelated")
            return {
                "intent": QueryIntent.NOT_ICE,
                "business_type": None,
            }

        logger.info(f"[IntentClassifier] Classified as: {business_type.value} (class_id={class_id})")
        return {
            "intent": QueryIntent.ICE_SCENE,
            "business_type": business_type,
        }

    except Exception as e:
        logger.error(f"[IntentClassifier] Error: {e}")
        # On error, default to monitoring to avoid blocking
        return {
            "intent": QueryIntent.ICE_SCENE,
            "business_type": BusinessType.MONITORING,
        }
