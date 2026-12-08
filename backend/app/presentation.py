"""Apresentação humana das evidências; nunca infere causa ou saúde sem dados."""
from datetime import datetime, timezone, timedelta
from html import escape
import math
import re
import hashlib
import json

CONCLUSIONS = {
    'insufficient_evidence': 'Evidências insuficientes',
    'dependency_degradation': 'Degradação de dependência observada',
    'healthy': 'Sem degradação detectada na janela analisada',
}
STATES = {'queued': 'Na fila', 'investigating': 'Em investigação', 'investigated': 'Investigação concluída',
          'awaiting_approval': 'Aguardando aprovação humana', 'executing': 'Executando ação aprovada',
          'observing': 'Observando resultado', 'recovered': 'Recuperação observada', 'needs_review': 'Revisão necessária',
          'failed': 'Investigação interrompida', 'pending': 'Aguardando aprovação', 'done': 'Concluída',
          'rejected': 'Rejeitada', 'expired': 'Expirada', 'unknown': 'Resultado de execução desconhecido',
          'not_applicable': 'Não aplicável', 'superseded': 'Substituída por nova proposta'}
OUTCOMES = {'recovered': 'Recuperação observada', 'inconclusive': 'Resultado inconclusivo',
            'worsened': 'Piora observada', 'no_improvement': 'Sem melhora observada'}

def date(value):
    if not value:
        return 'não informado'
    try:
        dt = datetime.fromtimestamp(value, timezone.utc) if isinstance(value, (float, int)) else datetime.fromisoformat(value.replace('Z', '+00:00'))
        return dt.astimezone(timezone.utc).strftime('%d/%m/%Y às %H:%M:%S UTC')
    except (ValueError, TypeError):
        return 'não informado'

def conclusion(report):
    return CONCLUSIONS.get(report.get('conclusion'), 'Resultado requer revisão')

def impact(report):
    text = report.get('impact', '')
    if not text or 'None' in text or report.get('conclusion') == 'insufficient_evidence':
        return 'Não foi possível quantificar o impacto com segurança: faltam amostras ou métricas suficientes. Isso não confirma que o serviço está saudável.'
    return text

def reason(origin):
    if origin == 'prometheus-rule':
        return 'Alerta automático de pedidos: taxa de erros acima de 20%, com pelo menos 10 pedidos por minuto, sustentada por 15 segundos. O alerta motivou a investigação; a causa ainda precisa ser confirmada pelas evidências.'
    return 'Investigação solicitada manualmente pelo operador para a janela abaixo. A abertura manual não comprova uma falha no serviço.'

def title(incident):
    result = 'Investigação automática iniciada' if not incident.report else conclusion(incident.report)
    return f'[{incident.service}] {result}'[:200]

def paragraph(text):
    return {'type': 'paragraph', 'content': [{'type': 'text', 'text': str(text)[:6000] or 'Não informado.'}]}

def description(incident, timeline, proposals, filename):
    report = incident.report
    origin = next((e.get('payload', {}).get('origin') for e in timeline if e['kind'] == 'created'), 'manual')
    content = []
    def section(heading, lines):
        content.append({'type': 'heading', 'attrs': {'level': 2}, 'content': [{'type': 'text', 'text': heading}]})
        content.extend(paragraph(line) for line in lines)
    section('Resumo da investigação', [f'Serviço: {incident.service} • Estado: {STATES.get(incident.state, incident.state)}',
                                       f'Resultado: {conclusion(report)}' if report else 'Investigação em andamento; o relatório ainda está sendo preparado.',
                                       impact(report) if report else 'Impacto e hipóteses ainda serão avaliados com métricas, logs e traces.'])
    section('Por que este registro foi aberto?', [reason(origin),
        f"Janela: {date(incident.request.get('start'))} até {date(incident.request.get('end'))}."])
    hypotheses = []
    for h in report.get('hypotheses', [])[:8]:
        references = ', '.join(h.get('support', [])) or 'sem referências'
        status = {'supported': 'com suporte nas evidências', 'refuted': 'contradita', 'uncertain': 'incerta'}.get(h.get('status'), 'requer revisão')
        hypotheses.append(f"{h.get('component', incident.service)}: {h.get('statement', '')} (hipótese {status}; evidências: {references}).")
        if h.get('contradictions'):
            hypotheses.append('Contradições: '+', '.join(h['contradictions']))
    if report.get('conclusion') == 'insufficient_evidence':
        hypotheses.insert(0, 'As interpretações abaixo são hipóteses do modelo. Com dados insuficientes, ausência de registros não comprova ausência de falha.')
    section('Hipóteses e evidências — causa não confirmada', hypotheses or ['Nenhuma hipótese validada disponível.'])
    section('O que falta verificar', report.get('missing_data') or ['Nenhuma lacuna adicional declarada pelo relatório.'])
    if proposals:
        p = proposals[-1]
        spec = p['spec']
        params = spec.get('parameters', {})
        action = [f"Proposta mais recente: {STATES.get(p['state'], p['state'])}.",
                  f"Troca de provedor de {params.get('expected', '?')} para {params.get('target', '?')} em {spec.get('target_service', 'payments')}; escopo: {spec.get('scope', 'local-lab')}.",
                  'A execução exige aprovação humana vinculada a esta proposta.']
        if p['state'] in ('not_applicable', 'unknown'):
            action.append('Motivo: '+execution_reason(p.get('result', {}).get('execution', {})))
        if p.get('result', {}).get('classification'):
            action.append('Resultado: '+OUTCOMES.get(p['result']['classification'], 'Requer revisão')+'. Recuperação não confirma causa raiz.')
    else:
        action = ['Nenhuma ação de remediação proposta ou executada por esta investigação. Não há aprovação pendente no Telegram.' if report else 'Nenhuma ação autorizada. A investigação está em andamento e poderá gerar uma proposta para aprovação humana.']
    section('Ação e situação atual', action)
    section('Próximos passos recomendados', report.get('next_checks') or ['Revisar as evidências e o resultado com o responsável pelo serviço.'])
    section('Detalhes técnicos', [f'Incidente TraceRoot: {incident.id}',
        f'Abra este incidente no painel TraceRoot. Referência da API: /api/incidents/{incident.id}.',
        f'Arquivo técnico: {filename}. Contém relatório completo, evidências coletadas (incluindo logs disponíveis), cronologia e propostas. A coleta é limitada à janela e ao orçamento da investigação; não é uma exportação integral do Loki.',
        'Este relatório é apoio à investigação e requer revisão humana. Correlação temporal não prova causalidade.'])
    return {'type': 'doc', 'version': 1, 'content': content}

def technical_attachment(incident, timeline, proposals):
    # Eventos de entrega não modificam o conteúdo diagnóstico, evitando novo anexo
    # somente porque o upload anterior gerou um evento integration_delivered.
    data = {'incident_id': incident.id, 'service': incident.service, 'state': incident.state,
            'request': incident.request, 'report': incident.report, 'evidence': incident.bundle,
            'timeline': [e for e in timeline if not e['kind'].startswith('integration_')],
            'proposals': proposals, 'usage': incident.usage,
            'collection_notice': 'Evidências coletadas na janela da investigação; podem conter recortes e limites explícitos.'}
    raw = ('TraceRoot — detalhes técnicos da investigação\n\n'+json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True)).encode('utf-8')
    digest = hashlib.sha256(raw).hexdigest()[:16]
    return f'traceroot-{incident.id}-{digest}.txt', raw

def execution_reason(execution):
    reason = execution.get('reason')
    metrics = execution.get('metrics', {})
    requests = metrics.get('services', {}).get('orders', {}).get('requests')
    if not execution.get('reason_code') and requests is not None and requests < 3:
        return 'Tráfego insuficiente no último minuto para revalidar a falha. Gere tráfego no Laboratório, aguarde novas métricas e crie uma nova proposta para aprovação.'
    return reason or 'O resultado da execução é incerto. Confira a rota no Laboratório antes de qualquer nova ação; não houve repetição automática.'

class TelegramMessage:
    """HTML seguro, com limite no texto visível, sem cortar tags ou entidades."""
    def __init__(self, heading, incident_id):
        self.parts = []
        self.remaining = 3500
        self.line(heading, 'b')
        self.line('TraceRoot · TR-'+str(incident_id)[:6].upper())

    def line(self, value='', tag=None):
        value = str(value)
        if self.remaining <= 1:
            return
        # Telegram mede unidades UTF-16; emojis fora do BMP ocupam duas unidades.
        units = len(value.encode('utf-16-le'))//2
        if units > self.remaining-1:
            value = value.encode('utf-16-le')[:max(0, self.remaining-2)*2].decode('utf-16-le', errors='ignore')+'…'
        self.remaining -= len(value.encode('utf-16-le'))//2+1
        safe = escape(value, quote=False)
        self.parts.append(f'<{tag}>{safe}</{tag}>' if tag else safe)

    def section(self, label, value):
        self.line()
        self.line(label, 'b')
        self.line(value)

    def render(self):
        return '\n'.join(self.parts)


def local_date(value):
    try:
        dt = datetime.fromtimestamp(float(value), timezone.utc).astimezone(timezone(timedelta(hours=-3)))
        return dt.strftime('%d/%m às %H:%M')+' · Brasília (UTC−3)'
    except (ValueError, TypeError, OverflowError):
        return 'Prazo indisponível; confira os detalhes técnicos.'


def service_label(value):
    return {'orders': 'Pedidos', 'payments': 'Pagamentos', 'provider': 'Provedor'}.get(value, str(value))


def route_label(value):
    return {'primary': 'principal', 'alternate': 'alternativo'}.get(value, str(value))


def friendly_metrics(payload):
    metrics = payload.get('metrics', {})
    values = metrics.get('services', {}).get('orders', {})
    if not values:
        # Compatibilidade com propostas já persistidas antes de incluir métricas.
        match = re.fullmatch(r'Pedidos/60 s: ([0-9.eE+-]+); erros: ([0-9.eE+-]+); p95: ([0-9.eE+-]+) s\.', payload.get('impact', ''))
        if match:
            values = dict(zip(('requests', 'error_rate', 'p95'), map(float, match.groups())))
    count, rate = values.get('requests'), values.get('error_rate')
    if (isinstance(count, (int, float)) and isinstance(rate, (int, float)) and
            math.isfinite(count) and math.isfinite(rate) and count >= 0 and 0 <= rate <= 1):
        requests = f'{count:,.0f}'.replace(',', '.')
        percent = f'{rate*100:.1f}'.rstrip('0').rstrip('.').replace('.', ',')
        return f'Cerca de {requests} pedidos no último minuto · {percent}% com falha.'
    return 'O impacto ainda não pôde ser quantificado com os dados disponíveis.'


def telegram_text(payload):
    iid = payload['incident_id']
    event = payload.get('event')
    spec = payload.get('spec', {})
    if event == 'details':
        m = TelegramMessage('🔎 Detalhes técnicos da proposta', iid)
        m.section('Estado da proposta', STATES.get(payload['state'], payload['state']))
        m.section('Identificação completa', 'Incidente: '+iid+'\nProposta: '+payload.get('proposal_id', 'não informada'))
        params = spec['parameters']
        m.section('Ação e escopo', f"switch_provider · {spec['target_service']}\n{params['expected']} → {params['target']}\n{spec['scope']}")
        m.section('Pré-condições', '\n'.join('• '+x for x in spec.get('preconditions', [])))
        m.section('Efeito esperado e reversão', spec['expected_effect']+'\n'+spec['rollback'])
        metrics = payload.get('metrics', {})
        orders = metrics.get('services', {}).get('orders', {})
        if orders:
            m.section('Métricas vinculadas à proposta', json.dumps(orders, ensure_ascii=False))
        refs = payload.get('evidence', [])
        if refs:
            m.section('Referências de evidências', ', '.join(refs)[:500])
        m.section('Validade da aprovação', local_date(spec['expires_at'])+'\n'+date(spec['expires_at']))
        m.line()
        m.line('Versão:', 'b')
        m.line(payload['version'], 'code')
        if payload['state'] in ('not_applicable', 'unknown'):
            m.section('Motivo e próximo passo', execution_reason(payload.get('execution', {})))
        elif payload['state'] == 'pending':
            m.section('Como continuar', 'Volte à mensagem original para aprovar ou rejeitar. Abrir detalhes não aprova nem executa a ação.')
        elif payload['state'] == 'observing':
            m.section('Próximo passo', 'A troca foi confirmada. Mantenha o tráfego ativo enquanto avaliamos a recuperação.')
        elif payload['state'] == 'done':
            m.section('Resultado', OUTCOMES.get(payload.get('result', {}).get('classification'), 'Requer revisão'))
        return m.render()
    if event == 'decision':
        approved = payload['decision'] == 'approve'
        m = TelegramMessage('✅ Aprovação recebida' if approved else '⛔ Proposta rejeitada', iid)
        params = payload['parameters']
        m.section('Sua decisão', f"Trocar o provedor {route_label(params['expected'])} pelo {route_label(params['target'])} em Pagamentos." if approved else 'Nenhuma ação será executada por esta proposta.')
        if approved:
            m.section('O que acontece agora', '1. Conferimos as métricas e a rota atual.\n2. Fazemos a troca se as condições ainda forem atendidas.\n3. Observamos o resultado e avisamos você.')
            m.line()
            m.line('Mantenha o tráfego do laboratório ativo. A aprovação autoriza a ação; não confirma a causa do incidente.', 'i')
        else:
            m.section('Próximo passo', 'Você pode revisar as evidências no painel e criar outra proposta quando necessário.')
        return m.render()
    if event == 'execution':
        execution = payload['execution']
        executed = execution.get('state') == 'executed'
        blocked = execution.get('state') == 'not_applicable'
        m = TelegramMessage('⏳ Troca realizada · acompanhando o resultado' if executed else '⚠️ Ação não executada' if blocked else '⚠️ Precisamos conferir a execução', iid)
        if executed:
            m.section('Tudo pronto para observar', f"A troca foi confirmada. Iniciamos a observação de {payload.get('observation_seconds', 75)} segundos para avaliar erros e tempo de resposta.")
            m.section('O que você precisa fazer', 'Mantenha o tráfego ativo. Ao final, enviaremos o resultado por aqui.')
        else:
            m.section('O que aconteceu', execution_reason(execution))
            m.section('Próximo passo', 'Este ciclo foi encerrado para revisão. Uma nova proposta exige nova aprovação; a recuperação ainda não foi confirmada.')
        return m.render()
    if event == 'detected':
        m = TelegramMessage('🚨 Incidente detectado automaticamente', iid)
        m.section('O que observamos', 'A taxa de erros nos pedidos ultrapassou o limite de alerta.')
        m.section('Já estamos investigando', 'Vamos analisar métricas, logs e rastros das requisições. Você pode acompanhar as etapas no painel.')
        m.line()
        m.line('Nenhuma ação foi executada. Se precisarmos da sua aprovação, avisaremos aqui.', 'i')
        return m.render()
    if spec:
        params = spec['parameters']
        m = TelegramMessage('🛡️ Precisamos da sua aprovação', iid)
        m.section('📊 O que está acontecendo', friendly_metrics(payload))
        hypotheses = payload.get('hypothesis', [])
        statement = next((h.get('statement', '') for h in hypotheses if isinstance(h, dict)), '')
        if statement:
            m.section('💡 Hipótese em investigação', statement[:360])
        m.section('🔄 Ação proposta', f"Trocar o provedor {route_label(params['expected'])} pelo {route_label(params['target'])} no serviço de {service_label(spec['target_service']).lower()}.")
        m.section('🎯 Objetivo', spec['expected_effect'][:180])
        m.section('↩️ Se for preciso voltar', 'A volta ao provedor anterior exige outra proposta e sua aprovação.')
        m.section('🧪 Onde será executada', 'Somente no laboratório local.' if spec['scope'] == 'local-lab' else spec['scope'])
        m.section('🕒 Você pode decidir até', local_date(spec['expires_at']))
        m.line()
        m.line('Revise a proposta e escolha abaixo. Os dados completos estão em Detalhes técnicos. Nenhuma ação será executada sem sua aprovação.', 'i')
        return m.render()
    if 'result' in payload:
        classification = payload['result'].get('classification')
        recovered = classification == 'recovered'
        m = TelegramMessage('✅ Recuperação observada' if recovered else '⚠️ Resultado precisa de atenção', iid)
        m.section('Como ficou', OUTCOMES.get(classification, 'Resultado requer revisão'))
        m.section('Próximo passo', 'Revise o post-mortem e as medidas preventivas no painel.' if recovered else 'Confira as métricas e os dados ausentes no painel antes de decidir por outra ação.')
        m.line()
        m.line('A recuperação após a ação não confirma, por si só, a causa raiz.', 'i')
        return m.render()
    report = payload.get('report', {})
    m = TelegramMessage('📋 Investigação concluída', iid)
    m.section('Resultado', conclusion(report))
    m.section('O que isso significa', 'Faltam dados para concluir o que aconteceu. Isso não confirma que o serviço está saudável.' if report.get('conclusion') == 'insufficient_evidence' else impact(report)[:500])
    m.section('Próximo passo', '; '.join(report.get('next_checks', []))[:600] or 'Revise o relatório no painel.')
    m.line()
    m.line('Nenhuma ação foi proposta; não há aprovação pendente.', 'i')
    return m.render()
