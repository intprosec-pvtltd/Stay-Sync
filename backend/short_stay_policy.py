"""Money is integer paise. No function in this module transfers money."""
CANCELLED = {'cancelled', 'no_show', 'rejected'}

def settlement(status, total, paid, refunded, deposit):
    retained = max(0, paid - refunded)
    accommodation = max(0, total - deposit)
    # Deposit is refundable only to the extent it was actually collected,
    # after accommodation is covered. Prior refunds reduce that amount.
    deposit_left = max(0, min(deposit - refunded, retained - accommodation)) if status == 'completed' else 0
    cancellation_left = retained if status in CANCELLED else 0
    return {'accommodation_charge': accommodation, 'net_received': retained,
            'refundable_deposit': deposit_left, 'cancellation_refund_limit': cancellation_left,
            'balance': max(0, total - retained) if status in {'approved','checked_in','checkout_requested','requested'} else 0}

def refund_allowed(action, status, total, paid, refunded, deposit, amount, reason=''):
    values = settlement(status, total, paid, refunded, deposit)
    if action == 'refund':
        return 0 < amount <= values['refundable_deposit']
    if action == 'cancellation_refund':
        return len(reason.strip()) >= 8 and 0 < amount <= values['cancellation_refund_limit']
    return False

def temporary_access(status, checked_in, checked_out, arrival, today):
    return status in {'checked_in','checkout_requested'} and checked_in > 0 and not checked_out and arrival <= today
