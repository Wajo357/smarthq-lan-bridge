
import asyncio, socket, struct, threading, time

from urllib.parse import urlencode, urljoin, urlparse, parse_qs

import aiohttp

from lxml import etree

from flask import request, render_template_string, redirect

from gehomesdk.clients.const import LOGIN_REGIONS, LOGIN_URL, OAUTH2_CLIENT_ID, OAUTH2_CLIENT_SECRET, OAUTH2_REDIRECT_URI

from gehomesdk.clients.async_login_flows import set_login_cookie



HTML_PAGE = """<!doctype html>

<html><head><meta name="viewport" content="width=device-width,initial-scale=1">

<title>GE SmartHQ Bridge</title>

<style>

body{font-family:system-ui,sans-serif;max-width:440px;margin:40px auto;padding:0 16px;background:#f5f7fa;color:#1f2937}

.card{background:#fff;padding:24px;border-radius:12px;box-shadow:0 2px 10px rgba(0,0,0,.08)}

h2{margin-top:0} input,select,button{width:100%;padding:10px;margin:8px 0 16px;border:1px solid #d1d5db;border-radius:8px;box-sizing:border-box;font-size:15px}

button{background:#2563eb;color:#fff;border:none;font-weight:600;cursor:pointer}

.ok{background:#ecfdf5;color:#065f46;padding:12px;border-radius:8px;margin-bottom:14px}

.err{background:#fef2f2;color:#991b1b;padding:12px;border-radius:8px;margin-bottom:14px}

li{margin:6px 0}

</style></head><body><div class="card">

<h2>GE SmartHQ LAN Bridge</h2>

{% if msg %}<div class="ok">{{ msg }}</div>{% endif %}

{% if err %}<div class="err">{{ err }}</div>{% endif %}

{% if connected and not show_login %}

  <div class="ok"><strong>Connected to SmartHQ</strong></div>

  <ul>{% for k, v in devices.items() %}<li><strong>{{ k.upper() }}</strong> ({{ v.mac_addr }})</li>{% endfor %}</ul>

  <form method="get"><input type="hidden" name="login" value="1"><button type="submit">Switch / Re-login SmartHQ Account</button></form>

{% else %}

  <form method="post" action="/setup">

    <label>GE SmartHQ Email</label><input type="email" name="email" required placeholder="you@example.com">

    <label>Password</label><input type="password" name="password" required>

    <label>Region</label><select name="region"><option value="US">North America (US)</option><option value="EU">Europe (EU)</option></select>

    {% if needs_token %}<label>Bridge Token</label><input type="password" name="token" required>{% endif %}

    <button type="submit">Connect SmartHQ Account</button>

  </form>

{% endif %}

</div></body></html>"""



async def browser_login(email, password, region):

    """Log in to SmartHQ. Returns (refresh_token, error); one of them is None."""

    async with aiohttp.ClientSession() as session:

        set_login_cookie(session, region)

        params = {"client_id": OAUTH2_CLIENT_ID, "response_type": "code", "access_type": "offline", "redirect_uri": OAUTH2_REDIRECT_URI}

        async with session.get(f"{LOGIN_URL}/oauth2/auth", params=params) as resp:

            html = await resp.text()

        etr = etree.HTML(html)

        post_data = {i.attrib["name"]: i.attrib["value"] for i in etr.xpath("//form[@id = 'frmsignin']//input") if "value" in i.keys()}

        post_data["username"] = email.strip()

        post_data["password"] = password

        async with session.post(f"{LOGIN_URL}/oauth2/g_authenticate", data=post_data, allow_redirects=False) as resp:

            loc = resp.headers.get("Location", "")

        if loc and "code=" not in loc:

            url = urljoin(LOGIN_URL, loc)

            async with session.get(url) as opt_resp:

                opt_html = await opt_resp.text()

            opt_etr = etree.HTML(opt_html)

            skip_data = {i.attrib["name"]: i.attrib["value"] for i in opt_etr.xpath("//form[@id = 'addMfaForm']//input") if "value" in i.keys()}

            async with session.post(f"{LOGIN_URL}/account/active/redirect", data=skip_data, allow_redirects=False) as skip_resp:

                loc = skip_resp.headers.get("Location", "")

        if "code=" not in loc:

            return None, "Login failed or MFA code required. Check credentials and region."

        auth_code = parse_qs(urlparse(loc).query)["code"][0]

        async with session.post(

            f"{LOGIN_URL}/oauth2/token",

            data={"grant_type": "authorization_code", "code": auth_code, "client_id": OAUTH2_CLIENT_ID, "client_secret": OAUTH2_CLIENT_SECRET, "redirect_uri": OAUTH2_REDIRECT_URI},

            auth=aiohttp.BasicAuth(OAUTH2_CLIENT_ID, OAUTH2_CLIENT_SECRET)

        ) as t_resp:

            tokens = await t_resp.json()

        if "refresh_token" not in tokens:

            return None, "Token exchange failed."

        return tokens["refresh_token"], None



def _serve_ssdp(port):

    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP) as sock:

        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)

        sock.bind(("", 1900))

        mreq = struct.pack("4s4s", socket.inet_aton("239.255.255.250"), socket.inet_aton("0.0.0.0"))

        sock.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP, mreq)

        while True:

            data, addr = sock.recvfrom(2048)

            msg = data.decode("utf-8", errors="ignore")

            if "M-SEARCH" not in msg or ("GESmartHQBridge" not in msg and "ssdp:all" not in msg):

                continue

            # Connecting a UDP socket sends nothing, it only picks the local address facing the hub.

            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:

                s.connect(addr)

                local_ip = s.getsockname()[0]

            reply = (

                "HTTP/1.1 200 OK\r\n"

                "CACHE-CONTROL: max-age=1800\r\n"

                f"LOCATION: http://{local_ip}:{port}/devices\r\n"

                "ST: urn:schemas-upnp-org:device:GESmartHQBridge:1\r\n"

                f"USN: uuid:ge-smarthq-bridge-{local_ip}\r\n\r\n"

            )

            sock.sendto(reply.encode("utf-8"), addr)



def start_ssdp_responder(port=5055):

    def _serve():

        while True:

            try:

                _serve_ssdp(port)

            except OSError as e:

                # For example, the network isn't up yet after a reboot.

                print(f"SSDP responder error, retrying in 10s: {e}", flush=True)

                time.sleep(10)

    threading.Thread(target=_serve, daemon=True).start()



def register_web_routes(app, loop, hub, token_ok, needs_token):

    @app.route("/", methods=["GET"])

    def index():

        return render_template_string(HTML_PAGE, connected=hub.connected, devices=hub.appliances(), needs_token=needs_token, show_login=request.args.get("login"), msg=request.args.get("msg"), err=request.args.get("err"))



    def login_error(text):

        return redirect("/?" + urlencode({"login": 1, "err": text}))



    @app.route("/setup", methods=["POST"])

    def setup_post():

        origin = request.headers.get("Origin")

        if origin and urlparse(origin).netloc != request.host:

            return "Cross-site login blocked", 403

        if not token_ok(request.form.get("token")):

            return login_error("Wrong bridge token.")

        region = request.form.get("region", "US")

        if region not in LOGIN_REGIONS:

            return login_error("Unknown region.")

        async def login():

            refresh_token, error = await browser_login(request_email, request_password, region)

            if error is None:

                await hub.login(refresh_token, region)

            return error

        request_email = request.form.get("email", "")

        request_password = request.form.get("password", "")

        future = asyncio.run_coroutine_threadsafe(login(), loop)

        try:

            error = future.result(timeout=45)

        except Exception as e:

            future.cancel()

            print(f"Login failed: {type(e).__name__}", flush=True)

            error = "Could not reach SmartHQ. Please try again."

        if error:

            return login_error(error)

        return redirect("/?" + urlencode({"msg": "Logged in. Appliances appear here within a minute."}))
