from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Subscription
from .serializers import subscription_summary


class SubscriptionView(APIView):
    """The current user's AI usage and daily limit. Nothing is sold in the app:
    a user who needs more messages support, and an admin raises the limit."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        sub = Subscription.for_user(request.user)
        return Response(subscription_summary(sub))
