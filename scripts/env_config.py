"""Read the project .env without disclosing credentials in diagnostics."""
import json
import sys
from pathlib import Path
from urllib.parse import urlsplit
import httpx
from dotenv import dotenv_values, set_key

ROOT = Path(__file__).resolve().parent.parent
ENV_FILE = ROOT / '.env'

def read_config(path=ENV_FILE):
    if not path.is_file():
        raise ValueError('Project .env is missing. Copy .env.example and fill it in.')
    values = {key: value for key, value in dotenv_values(path, encoding='utf-8-sig', interpolate=False).items() if value is not None}
    return values

def local_config():
    values = read_config()
    if values.get('LOCAL_DEV') != '1':
        raise ValueError('Local launcher requires LOCAL_DEV=1 in .env. Production uses Docker Compose.')
    for key in ('DJANGO_SECRET_KEY', 'BOT_INTERNAL_SECRET', 'LIVEKIT_API_KEY', 'LIVEKIT_API_SECRET'):
        if not values.get(key) or 'replace' in values[key]:
            raise ValueError(f'{key} must be configured in .env')
    if len(values['LIVEKIT_API_SECRET']) < 32:
        raise ValueError('LIVEKIT_API_SECRET must contain at least 32 characters')
    origin = values.get('APP_URL','').rstrip('/')
    expected_socket = 'wss://' + origin.removeprefix('https://') if values.get('HOTSPOT_ENABLED') == '1' else 'ws://127.0.0.1:7880'
    if values.get('LIVEKIT_URL') != 'http://127.0.0.1:7880' or values.get('LIVEKIT_PUBLIC_URL') != expected_socket:
        raise ValueError('Local LIVEKIT_URL or mode-specific LIVEKIT_PUBLIC_URL is invalid')
    address = urlsplit(values.get('APP_URL', ''))
    if values.get('APP_URL') != 'http://127.0.0.1:5173' and not (address.scheme == 'https' and address.hostname and not address.username and not address.password):
        raise ValueError('APP_URL must be the local app URL or a public HTTPS URL')
    if address.scheme == 'https' and (values.get('LOCAL_DEMO_ENABLED') != '0' or values.get('DEBUG') != '0'):
        raise ValueError('Public HTTPS requires LOCAL_DEMO_ENABLED=0 and DEBUG=0')
    if values.get('HOTSPOT_ENABLED') == '1' and (address.scheme != 'https' or values.get('TUNNEL_ENABLED') != '1'):
        raise ValueError('Hotspot mode requires the HTTPS tunnel')
    values['SQLITE_TEST'] = '0'
    return values

def verify_bot():
    values = read_config()
    token = values.get('BOT_TOKEN', '').strip()
    if not token or 'replace' in token:
        print('BOT_TOKEN is empty or a placeholder. Add it to .env.')
        return 1
    try:
        with httpx.Client(timeout=25) as client:
            response = client.post('https://api.telegram.org/bot' + token + '/getMe')
        if response.status_code == 401:
            print('Telegram rejected BOT_TOKEN (401). Check the token in .env.')
            return 1
        if not response.is_success:
            print(f'Telegram getMe failed (HTTP {response.status_code}). Token has not been printed.')
            return 1
        data = response.json()
        bot = data.get('result', {})
        if not data.get('ok') or not bot.get('is_bot') or not bot.get('username'):
            print('Telegram returned an unexpected getMe response.')
            return 1
    except (httpx.HTTPError, ValueError):
        # Request exceptions may contain the token-bearing URL: never print them.
        print('Could not reach Telegram getMe. Check internet access and retry. Token has not been printed.')
        return 1
    set_key(str(ENV_FILE), 'BOT_USERNAME', bot['username'], quote_mode='always')
    print('Telegram getMe OK. BOT_USERNAME saved: @' + bot['username'])
    print('No messages sent and no webhook changed.')
    if not values.get('TEACHER_IDS', '').strip():
        print('Real TEACHER_IDS is still empty. Add your user ID after the bot /id command is available.')
    return 0


def telegram_request(method, payload=None):
    values = read_config()
    token = values.get('BOT_TOKEN', '').strip()
    if not token:
        raise ValueError('BOT_TOKEN is missing')
    try:
        response = httpx.post('https://api.telegram.org/bot' + token + '/' + method, json=payload or {}, timeout=25)
        data = response.json()
        if not response.is_success or not data.get('ok'):
            raise ValueError(f'Telegram {method} failed (HTTP {response.status_code}); no credentials printed.')
        return data['result']
    except (httpx.HTTPError, ValueError) as error:
        if isinstance(error, ValueError) and str(error).startswith('Telegram '):
            raise error
        raise ValueError(f'Telegram {method} could not be reached; no credentials printed.') from None

def prepare_tunnel():
    for key, value in {'LOCAL_DEMO_ENABLED':'0','DEBUG':'0','TUNNEL_ENABLED':'1'}.items():
        set_key(str(ENV_FILE),key,value,quote_mode='always')
    print('Public tunnel mode enabled; local demo login and debug output disabled.')

def set_tunnel_url(url):
    address = urlsplit(url)
    if address.scheme != 'https' or not address.hostname or not address.hostname.endswith('.trycloudflare.com') or address.path not in ('','/') or address.query or address.fragment or address.username or address.password:
        raise ValueError('Expected a Cloudflare Quick Tunnel HTTPS origin')
    values = read_config()
    hosts = [h.strip() for h in values.get('ALLOWED_HOSTS','localhost,127.0.0.1,backend').split(',') if h.strip() and not h.endswith('.trycloudflare.com')]
    hosts.append(address.hostname)
    set_key(str(ENV_FILE),'APP_URL',url.rstrip('/'),quote_mode='always')
    if values.get('HOTSPOT_ENABLED')=='1':
        set_key(str(ENV_FILE),'LIVEKIT_PUBLIC_URL','wss://'+address.hostname,quote_mode='always')
    set_key(str(ENV_FILE),'ALLOWED_HOSTS',','.join(dict.fromkeys(hosts)),quote_mode='always')
    print('APP_URL and allowed hostname updated in .env.')

def enable_hotspot():
    values=read_config()
    origin=urlsplit(values.get('APP_URL',''))
    if (values.get('LOCAL_DEV')!='1' or values.get('TUNNEL_ENABLED')!='1' or origin.scheme!='https' or
            not origin.hostname or not origin.hostname.endswith('.trycloudflare.com')):
        raise ValueError('Start the local HTTPS tunnel before enabling hotspot mode.')
    for key,value in {'HOTSPOT_ENABLED':'1','LOCAL_DEMO_ENABLED':'0','DEBUG':'0','LIVEKIT_PUBLIC_URL':'wss://'+origin.hostname}.items():
        set_key(str(ENV_FILE),key,value,quote_mode='always')
    print('Hotspot WSS enabled; demo login remains disabled on the public backend.')

def webhook_status():
    values=read_config()
    info=telegram_request('getWebhookInfo')
    expected=values['APP_URL'].rstrip('/')+'/telegram/webhook'
    if info.get('url') != expected:
        raise ValueError('Telegram webhook URL does not match the running tunnel yet')
    menu=telegram_request('getChatMenuButton')
    if menu.get('web_app',{}).get('url','').rstrip('/') != values['APP_URL'].rstrip('/'):
        raise ValueError('Telegram Mini App menu does not match the tunnel yet')
    print('PASS: Telegram webhook and Mini App menu match the current tunnel.')
    print('Pending Telegram updates:',info.get('pending_update_count',0))

def remove_own_webhook():
    values=read_config()
    info=telegram_request('getWebhookInfo')
    if info.get('url') == values.get('APP_URL','').rstrip('/')+'/telegram/webhook':
        telegram_request('deleteWebhook',{'drop_pending_updates':False})
        print('Stopped this tunnel webhook; pending updates preserved.')

def main():
    action = sys.argv[1] if len(sys.argv) > 1 else 'check'
    try:
        if action == 'hotspot':
            enable_hotspot()
        elif action == 'prepare-tunnel':
            prepare_tunnel()
        elif action == 'tunnel-url':
            set_tunnel_url(sys.argv[2])
        elif action == 'webhook-status':
            webhook_status()
        elif action == 'stop-webhook':
            remove_own_webhook()
        elif action == 'export':
            print(json.dumps(local_config()))
        elif action == 'verify':
            return verify_bot()
        elif action == 'check':
            values = local_config()
            print('Local configuration OK: project .env is the source.')
            print('BOT_TOKEN: ' + ('set (hidden)' if values.get('BOT_TOKEN') else 'empty'))
            print('TEACHER_IDS: ' + ('set (hidden)' if values.get('TEACHER_IDS') else 'not configured'))
            print('Demo accounts: ' + ('enabled locally' if values.get('LOCAL_DEMO_ENABLED') == '1' else 'disabled'))
        else:
            raise ValueError('Expected check, export or verify')
    except ValueError as error:
        print(str(error), file=sys.stderr)
        return 1
    return 0

if __name__ == '__main__':
    raise SystemExit(main())
