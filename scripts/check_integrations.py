#!/usr/bin/env python3
"""Valida Jira e Telegram sem criar tickets, enviar mensagens ou ativar o backend."""
import base64
import json
from pathlib import Path
import sys
import urllib.error
import urllib.parse
import urllib.request

ROOT = Path(__file__).resolve().parents[1]

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def read_env(path):
    values = {}
    for raw in path.read_text().splitlines():
        line = raw.strip()
        if line and not line.startswith('#') and '=' in line:
            key, value = line.split('=', 1)
            values[key.strip()] = value.strip().strip('\"\x27')
    return values


def get_json(url, headers=None):
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    request = urllib.request.Request(url, headers=headers or {})
    try:
        with opener.open(request, timeout=15) as response:
            return json.loads(response.read(512_000)), None
    except urllib.error.HTTPError as exc:
        return None, f'HTTP {exc.code}'
    except Exception as exc:
        # Não imprimir URLs de bot, credenciais ou corpos das respostas.
        return None, type(exc).__name__


def check(env):
    result = {'read_only': True, 'messages_sent': 0, 'tickets_created': 0,
              'notice': 'Valida acesso e configuração; não testa entrega de mensagens ou criação de tickets.'}
    base = env.get('JIRA_URL', '').rstrip('/')
    project = env.get('JIRA_PROJECT', '')
    host = urllib.parse.urlsplit(base)
    if host.scheme != 'https' or not (host.hostname or '').endswith('.atlassian.net') and host.hostname != 'api.atlassian.com':
        result['jira'] = {'ok': False, 'error': 'Configure uma URL HTTPS Atlassian válida'}
    elif not all(env.get(k) for k in ('JIRA_EMAIL', 'JIRA_API_TOKEN', 'JIRA_PROJECT')):
        result['jira'] = {'ok': False, 'error': 'Configuração incompleta'}
    else:
        auth = base64.b64encode((env['JIRA_EMAIL']+':'+env['JIRA_API_TOKEN']).encode()).decode()
        headers = {'Authorization': 'Basic '+auth, 'Accept': 'application/json'}
        identity, identity_error = get_json(base+'/rest/api/3/myself', headers)
        metadata, project_error = get_json(base+'/rest/api/3/project/'+urllib.parse.quote(project, safe=''), headers)
        jira = {'ok': not identity_error and not project_error, 'authentication': identity_error or 'OK', 'project': project, 'project_access': project_error or 'OK'}
        if metadata:
            types = [t['name'] for t in metadata.get('issueTypes', []) if not t.get('subtask')]
            jira['available_issue_types'] = types
            jira['configured_issue_type'] = env.get('JIRA_ISSUE_TYPE', 'Task')
            jira['issue_type_matches'] = jira['configured_issue_type'] in types
            if not jira['issue_type_matches']:
                jira['ok'] = False
            query = urllib.parse.urlencode({'projectKey': project, 'permissions': 'BROWSE_PROJECTS,CREATE_ISSUES,EDIT_ISSUES,CREATE_ATTACHMENTS'})
            permissions, permission_error = get_json(base+'/rest/api/3/mypermissions?'+query, headers)
            jira['permissions_check'] = permission_error or 'OK'
            if permissions:
                jira['permissions'] = {k: bool(v.get('havePermission')) for k, v in permissions.get('permissions', {}).items()}
                jira['ok'] = jira['ok'] and all(jira['permissions'].get(k, False) for k in ('BROWSE_PROJECTS', 'CREATE_ISSUES', 'EDIT_ISSUES', 'CREATE_ATTACHMENTS'))
            elif permission_error:
                jira['ok'] = False
        result['jira'] = jira
    token = env.get('TELEGRAM_BOT_TOKEN', '')
    if not token:
        result['telegram'] = {'ok': False, 'error': 'Token ausente'}
    else:
        api = 'https://api.telegram.org/bot'+token
        me, me_error = get_json(api+'/getMe')
        webhook, webhook_error = get_json(api+'/getWebhookInfo')
        telegram = {'ok': not me_error and not webhook_error, 'authentication': me_error or 'OK'}
        if me:
            telegram['bot_username'] = me.get('result', {}).get('username')
        if webhook:
            telegram['webhook_configured'] = bool(webhook.get('result', {}).get('url'))
            if telegram['webhook_configured']:
                telegram['ok'] = False
        chat_id = env.get('TELEGRAM_CHAT_ID', '')
        user_id = env.get('TELEGRAM_USER_ID', '')
        telegram['authorized_user_configured'] = user_id.isdigit()
        if chat_id.lstrip('-').isdigit():
            chat, error = get_json(api+'/getChat?'+urllib.parse.urlencode({'chat_id': chat_id}))
            telegram['chat_access'] = error or 'OK'
            telegram['chat_type'] = chat.get('result', {}).get('type') if chat else None
            telegram['ok'] = telegram['ok'] and not error and user_id.isdigit()
        else:
            telegram['chat_access'] = 'ID não configurado'
            telegram['ok'] = False
        result['telegram'] = telegram
    result['configured_external_writes'] = env.get('ALLOW_EXTERNAL_WRITES', 'false').lower() == 'true'
    return result


def main():
    path = ROOT/'.env'
    if not path.exists():
        print('Crie .env a partir de .env.example e preencha as credenciais.')
        raise SystemExit(1)
    result = check(read_env(path))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    raise SystemExit(0 if result['jira']['ok'] and result['telegram']['ok'] else 1)


if __name__ == '__main__':
    main()
