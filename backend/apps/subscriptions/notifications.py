from .models import SubscriptionRequest
from .plans import PLANS, TIERS


def notify_subscription_request(req: SubscriptionRequest) -> None:
    """Alert the admins' Telegram group that a user asked to subscribe, so an
    admin can contact them to arrange payment. Best-effort, never raises."""
    from core.telegram import send_telegram_message

    plan = PLANS.get(req.plan, {})
    tier = TIERS.get(plan.get("tier", ""), {}).get("label", "?")
    user = req.user
    name = f" ({user.display_name})" if getattr(user, "display_name", "") else ""
    send_telegram_message(
        "\U0001f4b3 New subscription request\n"
        f"User: {user.email}{name}\n"
        f"Plan: {tier} · {plan.get('label', req.plan)} — ${plan.get('price_usd', '?')}\n"
        f"Request #{req.id}: approve it in the admin once paid."
    )
