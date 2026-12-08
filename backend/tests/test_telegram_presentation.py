import asyncio
from dataclasses import replace
from html.parser import HTMLParser
from unittest.mock import AsyncMock
from app.presentation import telegram_text, friendly_metrics, local_date
import app.integrations as adapters

IID = 'db8c759929ca440e82a25ab78cf2ce33'
PID = '7a371ebaf22149e4b084a8d7a11cf391'
SPEC = {'parameters': {'expected': 'primary', 'target': 'alternate'}, 'target_service': 'payments',
        'scope': 'local-lab', 'expected_effect': 'Reduzir erros e latência de pedidos',
        'rollback': 'Nova proposta aprovada', 'expires_at': 1795284229, 'preconditions': ['Rota atual = primary']}


def payload():
    return {'incident_id': IID, 'proposal_id': PID, 'version': 'a'*64, 'spec': SPEC,
            'impact': 'Pedidos/60 s: 369.0184290979743; erros: 1.0; p95: 0.8784800768236113 s.',
            'evidence': ['E001', 'E002'], 'hypothesis': [{'statement': 'Falhas na comunicação com o provedor.'}]}


class MessageParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack, self.text, self.tags = [], [], []
    def handle_starttag(self, tag, attrs):
        assert tag in {'b', 'i', 'code'} and not attrs
        self.stack.append(tag)
        self.tags.append(tag)
    def handle_endtag(self, tag):
        assert self.stack.pop() == tag
    def handle_data(self, value):
        self.text.append(value)


def plain(text):
    parser = MessageParser()
    parser.feed(text)
    assert not parser.stack
    return ''.join(parser.text)


def test_main_proposal_is_readable_and_moves_identifiers_to_details():
    text = telegram_text(payload())
    readable = plain(text)
    assert '<b>' in text and 'TR-DB8C75' in readable
    assert '369 pedidos' in readable and '100% com falha' in readable
    assert 'provedor principal pelo alternativo' in readable
    assert 'Brasília' in readable and '15:03' in readable
    assert IID not in readable and 'a'*64 not in readable and 'E001' not in readable
    assert '0.878480' not in readable and 'Detalhes técnicos' in readable
    assert len(readable) < 1500


def test_model_text_is_escaped_instead_of_injecting_telegram_html():
    p = payload()
    p['hypothesis'] = [{'statement': '<a href="tg://user?id=1">Clique</a> & <b>teste</b>'}]
    text = telegram_text(p)
    assert '&lt;a href=' in text and '&amp;' in text and '<a href=' not in text
    assert '<a href=' in plain(text)


def test_long_untrusted_fields_never_break_html_or_utf16_limit():
    p = payload()
    p['hypothesis'] = [{'statement': '😀<&>'*9000}]
    p['spec'] = {**SPEC, 'scope': '😀<&>'*9000, 'expected_effect': '😀<&>'*9000}
    text = telegram_text(p)
    visible = plain(text)
    assert len(visible.encode('utf-16-le'))//2 <= 3500
    assert '�' not in text


def test_technical_details_keep_full_version_ids_evidence_and_raw_routes():
    p = {**payload(), 'event': 'details', 'state': 'pending', 'metrics': {'services': {'orders': {'requests': 369., 'error_rate': 1., 'p95': .878}}}}
    text = plain(telegram_text(p))
    assert IID in text and PID in text and 'a'*64 in text
    assert 'E001' in text and 'primary → alternate' in text
    assert '0.878' in text and 'Pré-condições' in text and 'UTC' in text


def test_partial_or_invalid_metrics_are_not_displayed_as_healthy():
    for p in ({'impact': 'Pedidos/60 s: None; erros: None; p95: None s.'},
              {'metrics': {'services': {'orders': {'requests': 10, 'error_rate': float('nan')}}}},
              {'metrics': {'services': {'orders': {'requests': 10, 'error_rate': 4}}}}):
        assert 'não pôde ser quantificado' in friendly_metrics(p)
    assert local_date(None).startswith('Prazo indisponível')


def test_approval_keyboard_keeps_same_immutable_callback_ids(monkeypatch):
    call = AsyncMock(return_value={'message_id': 1})
    monkeypatch.setattr(adapters, 'telegram_call', call)
    monkeypatch.setattr(adapters, 'settings', replace(adapters.settings, telegram_mode='real'))
    asyncio.run(adapters.telegram_send(payload()))
    method, body = call.call_args.args
    assert method == 'sendMessage' and body['parse_mode'] == 'HTML'
    rows = body['reply_markup']['inline_keyboard']
    assert [b['callback_data'] for row in rows for b in row] == ['a:'+PID, 'r:'+PID, 'd:'+PID]
    assert rows[1][0]['text'] == '🔎 Detalhes técnicos'
    plain(body['text'])


def test_status_notifications_offer_details_without_new_approval_buttons(monkeypatch):
    call = AsyncMock(return_value={'message_id': 1})
    monkeypatch.setattr(adapters, 'telegram_call', call)
    monkeypatch.setattr(adapters, 'settings', replace(adapters.settings, telegram_mode='real'))
    notice = {'incident_id': IID, 'proposal_id': PID, 'event': 'execution',
              'execution': {'state': 'not_applicable', 'reason': 'Sem tráfego suficiente.'}}
    asyncio.run(adapters.telegram_send(notice))
    body = call.call_args.args[1]
    assert body['reply_markup']['inline_keyboard'] == [[{'text': '🔎 Detalhes técnicos', 'callback_data': 'd:'+PID}]]
    assert 'Sem tráfego suficiente.' in plain(body['text'])
