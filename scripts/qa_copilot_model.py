"""Synthetic loopback-only chat-completions simulator for manual Build 6031 QA.

This is not a language model. It tests the same HTTP and multi-turn conversation
contract without sending data outside the PC or requiring paid credentials.
Launch only as: python scripts/qa_copilot_model.py --qa
"""
import argparse
import json
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

MODEL = 'staysync-qa-simulator'
KEY = 'staysync-qa-local-only'
PATH = '/v1/chat/completions'


def response_for(messages):
    system = messages[0]['content']
    question = messages[-1]['content'].strip()
    docs = system.partition('Documentation:\n')[2]
    first = next((line for line in docs.splitlines() if ': ' in line and not line.startswith('Available feature guide titles')), '')
    title, _, guide = first.partition(': ')
    has_history = len(messages) > 2
    if re.fullmatch(r'(hi|hello|hey|good morning|good afternoon|good evening)[.!?]*', question, re.I):
        answer = 'Hello! I’m the Stay Sync QA simulator. Ask me how to use a feature, then ask a follow-up.'
    elif re.fullmatch(r'(thanks|thank you|thankyou)[.!?]*', question, re.I):
        answer = 'You’re welcome! You can test another feature whenever you like.'
    elif title and guide:
        follow = has_history and bool(re.search(r'\b(next|then|it|that|more|again|continue|steps|where|how)\b', question, re.I))
        prefix = f'Continuing the conversation about {title}:' if follow else f'Here’s how to use {title}:'
        answer = f'{prefix}\n\n{guide}\n\nYou can ask what to do next.'
    else:
        answer = 'I’m testing the conversation flow. Ask about a Stay Sync feature such as rent, food polls, or your profile.'
    return answer


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        # Never print message content, headers, provider keys, or user data.
        pass

    def send_json(self, status, payload):
        data = json.dumps(payload, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        if self.path != PATH:
            return self.send_json(404, {'error': 'QA endpoint not found'})
        if self.headers.get('Authorization') != 'Bearer '+KEY:
            return self.send_json(401, {'error': 'Invalid QA key'})
        try:
            length = int(self.headers.get('Content-Length', '0'))
            if not 0 < length <= 90000:
                raise ValueError('invalid size')
            payload = json.loads(self.rfile.read(length))
            messages = payload['messages']
            if (payload['model'] != MODEL or not isinstance(messages, list)
                    or not 2 <= len(messages) <= 10
                    or messages[0]['role'] != 'system' or messages[-1]['role'] != 'user'
                    or not all(isinstance(m.get('content'), str) and len(m['content']) <= 30000
                               and m.get('role') in ('system', 'user', 'assistant') for m in messages)):
                raise ValueError('invalid message payload')
            answer = response_for(messages)
            print(f'QA simulated response; previous turns={(len(messages)-2)//2}', flush=True)
            return self.send_json(200, {'model': MODEL, 'choices': [{'message': {'role': 'assistant', 'content': answer}}]})
        except (KeyError, TypeError, ValueError, AttributeError, IndexError):
            return self.send_json(400, {'error': 'Invalid simulated model request'})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--qa', action='store_true')
    parser.add_argument('--port', type=int, default=8011)
    args = parser.parse_args()
    if not args.qa:
        parser.error('Pass --qa to explicitly enable the local simulator.')
    if not 1024 <= args.port <= 65535:
        parser.error('Choose a non-privileged TCP port.')
    with ThreadingHTTPServer(('127.0.0.1', args.port), Handler) as server:
        print(f'Stay Sync QA simulator running on http://127.0.0.1:{args.port}{PATH}', flush=True)
        print('Synthetic responses only; no live model, no external calls.', flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == '__main__':
    main()
