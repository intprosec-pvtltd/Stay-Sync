"""Guest invitation with equivalent plain-text and HTML content; no external assets."""
from html import escape


def invitation_content(b, token, note, *, reset=False):
    fields = [('Property', b.property_name), ('Room', b.room_name), ('Arrival', b.arrival),
              ('Departure', b.departure), ('Guests', b.guests),
              ('Total (including deposit)', f'INR {b.total/100:.2f}'),
              ('Deposit', f'INR {b.deposit/100:.2f}')]
    instructions = ['Open the Stay Sync Manage mobile app and select Short Stay Guest sign in.',
                    'Choose First visit and enter your booking ID and activation code.',
                    'Create and confirm your own password (at least 8 characters, including uppercase, lowercase, a number and a symbol), then select Activate & sign in.',
                    'For future visits, select Sign in again and use your booking ID and password.']
    heading='Reset your guest password' if reset else 'Your stay is confirmed'
    explanation='Your PG owner requested a guest password reset. Use the new one-time code to choose a new password. Your current password remains valid until you complete the reset.' if reset else 'Your short stay has been approved. Here are your booking details.'
    body = '\n'.join([f'Hello {b.name},', '', heading, explanation, '', 'BOOKING DETAILS',
                     *[f'{k}: {v}' for k,v in fields], '', 'GUEST ACTIVATION',
                     f'Booking ID: {b.id}', f'Activation code: {token}', '',
                     *[f'{i}. {v}' for i,v in enumerate(instructions,1)], '',
                     'The activation code expires in 24 hours and can be used only once.',
                     f'Owner response: {note}', '', 'Never share your activation code or password.',
                     'If the code expires, ask your PG owner to resend the invitation.', '', 'Stay Sync Manage | IntProSec'])
    esc = lambda v: escape(str(v))
    rows = ''.join(f'<tr><td style="padding:8px;color:#475569">{esc(k)}</td><td style="padding:8px;font-weight:bold">{esc(v)}</td></tr>' for k,v in fields)
    steps = ''.join(f'<li style="margin-bottom:10px">{esc(v)}</li>' for v in instructions)
    html = f'''<!doctype html><html><body style="background:#f1f5f9;font-family:Arial,sans-serif;color:#172033;margin:0;padding:24px 10px"><div style="max-width:620px;margin:auto;background:white;border:1px solid #dbe3ed;border-radius:14px;overflow:hidden"><div style="background:#172033;color:white;padding:24px"><small>STAY SYNC MANAGE</small><h1 style="margin:8px 0;font-size:25px">{esc(heading)}</h1></div><div style="padding:24px"><p>Hello {esc(b.name)},</p><p>{esc(explanation)}</p><h2 style="font-size:18px">Booking details</h2><table style="width:100%;border-collapse:collapse;background:#f8fafc">{rows}</table><h2 style="font-size:18px">Activate guest access</h2><div style="background:#eff6ff;border:1px solid #bfdbfe;padding:16px;border-radius:8px;overflow-wrap:anywhere"><small>BOOKING ID</small><p style="font-family:monospace;word-break:break-all">{esc(b.id)}</p><small>ONE-TIME ACTIVATION CODE</small><p style="font-family:monospace;word-break:break-all">{esc(token)}</p></div><ol style="padding-left:20px">{steps}</ol><p><strong>Valid for 24 hours. Use only once.</strong></p><p>Owner response: {esc(note)}</p><p style="color:#475569">Never share the activation code or password. If the code expires, contact your PG owner for a new invitation.</p></div><div style="padding:18px;background:#f8fafc;color:#475569;font-size:12px">Stay Sync Manage · By IntProSec</div></div></body></html>'''
    return body, html
