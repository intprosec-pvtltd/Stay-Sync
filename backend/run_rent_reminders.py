import json
import logging
import os


def main():

    logging.basicConfig(level=logging.INFO)

    enabled = os.getenv(
        'RENT_REMINDERS_ENABLED', 'false'
    ).strip().lower() == 'true'

    if not enabled:
        print(json.dumps({
            'enabled': False,
            'created': 0,
            'message': 'Automatic rent reminders are disabled'
        }))
        return 0

    from rent_scheduler import run_rent_reminder_scheduler

    try:
        result = run_rent_reminder_scheduler()
        print(json.dumps(result))
        return 1 if result.get('failed') else 0

    except Exception:
        logging.exception('Rent reminder execution failed')
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
