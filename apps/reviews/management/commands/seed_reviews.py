"""Fill the reviews app with demo data."""

import random
from typing import Any

from django.core.management.base import (
    BaseCommand,
    CommandError,
    CommandParser,
)
from django.db import transaction

from apps.appointments.models import Appointment
from apps.reviews.models import Review

# Most visits are good, so high ratings are more likely.
RATINGS = (5, 5, 5, 4, 4, 4, 3, 2, 1)
COMMENTS: dict[int, tuple[str, ...]] = {
    5: ("Excellent doctor, very attentive.", "Everything was perfect."),
    4: ("Good visit, short waiting time.", "Helpful advice, thank you."),
    3: ("It was fine, nothing special.", ""),
    2: ("The doctor was in a hurry.", "Long waiting time."),
    1: ("I did not get the help I needed.",),
}
REVIEW_SHARE = 0.8  # 80% of completed visits get a review


class Command(BaseCommand):
    """Create reviews for completed appointments."""

    help = (
        "Create a review for about 80% of completed appointments without "
        "one. Run seed_appointments first."
    )

    def add_arguments(self, parser: CommandParser) -> None:
        """Add the --clear flag."""
        parser.add_argument(
            "--clear",
            action="store_true",
            help="Delete all reviews first.",
        )

    @transaction.atomic
    def handle(self, *args: Any, **options: Any) -> None:
        """Create the reviews; running twice creates no duplicates."""
        if options["clear"]:
            deleted, _ = Review.objects.all().delete()
            self.stdout.write(f"Deleted {deleted} reviews.")

        completed = Appointment.objects.filter(
            status=Appointment.Status.COMPLETED
        )
        if not completed.exists():
            raise CommandError(
                "No completed appointments. Run seed_appointments first."
            )

        without_review = completed.filter(reviews__isnull=True)
        reviews = []
        for appointment in without_review:
            if random.random() > REVIEW_SHARE:
                continue
            rating = random.choice(RATINGS)
            reviews.append(
                Review(
                    appointment=appointment,
                    rating=rating,
                    comment=random.choice(COMMENTS[rating]),
                )
            )
        Review.objects.bulk_create(reviews)

        self.stdout.write(
            self.style.SUCCESS(f"Reviews: {len(reviews)} created")
        )
