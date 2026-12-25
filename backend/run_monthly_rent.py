import json
import logging
import os


def main():
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s %(levelname)s %(name)s %(message)s'
    )

    enabled = os.getenv(
        'MONTHLY_RENT_AUTOMATION_ENABLED',
        'false'
    ).strip().lower() == 'true'

    if not enabled:
        print(json.dumps({
            'enabled': False,
            'created': 0,
            'message': 'Monthly rent automation is disabled'
        }))
        return 0

    from rent_scheduler import run_monthly_rent_scheduler

    try:
        result = run_monthly_rent_scheduler()

        print(json.dumps(result, default=str))

        return 1 if result.get('failed', 0) else 0

    except Exception:
        logging.exception('Monthly rent scheduler execution failed')
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
