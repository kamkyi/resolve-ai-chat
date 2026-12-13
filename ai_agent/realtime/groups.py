"""Channel group names. One place so producers and consumers never drift apart."""


def shop_staff(shop_id) -> str:
    return f"shop_{shop_id}_staff"


def conversation(conversation_id) -> str:
    return f"conversation_{conversation_id}"


PLATFORM = "platform_staff"
