"""Load the content of the WSE and Follow-Through instruments (Forms 01 to 05) into the database.

Run:  python manage.py load_instruments
Safe to run many times: existing rows are updated, never duplicated. It holds NO demo people or schools,
so it is the command to use on a real installation (seed_demo calls it and then adds dummy data).
"""
from django.core.management.base import BaseCommand

from tracker import instruments as ins
from tracker.models import ASPECTS, Aspect, Indicator, LessonIndicator, RecordItem


class Command(BaseCommand):
    help = "Load the seven Aspects, 75 Form 03 indicators, 35 lesson indicators and 34 school records"

    def handle(self, *args, **opts):
        for n, name, issues in ASPECTS:
            Aspect.objects.update_or_create(number=n, defaults={"name": name, "key_issues": issues})

        count = 0
        for aspect_no, texts in ins.FORM03_INDICATORS.items():
            aspect = Aspect.objects.get(number=aspect_no)
            for order, text in enumerate(texts, start=1):
                Indicator.objects.update_or_create(aspect=aspect, order=order,
                                                   defaults={"numeral": ins.roman(order), "text": text})
                count += 1

        n = 0
        for area, texts in ins.LESSON_INDICATORS:
            for text in texts:
                n += 1
                LessonIndicator.objects.update_or_create(number=n, defaults={"content_area": area, "text": text})

        for category, names in ((RecordItem.STATUTORY, ins.STATUTORY_RECORDS),
                                (RecordItem.NON_STATUTORY, ins.NON_STATUTORY_RECORDS)):
            for number, name in enumerate(names, start=1):
                RecordItem.objects.update_or_create(category=category, number=number, defaults={"name": name})

        self.stdout.write(self.style.SUCCESS(
            f"Loaded {Aspect.objects.count()} Aspects, {count} indicators, {n} lesson indicators, "
            f"{RecordItem.objects.count()} school records."))
