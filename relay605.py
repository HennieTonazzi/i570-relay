#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""i605 relay（GitHub Actions runner 侧）：读 reqs605.json -> 顺序执行 -> 写 i605resp.json
支持：GET/POST、自定义头、cookie jar、follow(可选)、multipart 上传、保留响应头原文。"""
import json
import ssl
import time
import urllib.error
import urllib.request

UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/152.0.0.0 Safari/537.36")
CTX = ssl.create_default_context()
CTX.check_hostname = False
CTX.verify_mode = ssl.CERT_NONE


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


OPENER_NR = urllib.request.build_opener(
    urllib.request.HTTPSHandler(context=CTX), NoRedirect())
OPENER_F = urllib.request.build_opener(
    urllib.request.HTTPSHandler(context=CTX))
JAR = {}


def host_of(url):
    return url.split("/")[2].split(":")[0].lower()


def jar_get(host):
    out = {}
    for k, v in JAR.items():
        if host == k or host.endswith("." + k) or k.endswith("." + host):
            out.update(v)
    return out


def jar_store(host, headers):
    vals = []
    try:
        vals = headers.get_all("Set-Cookie") or []
    except Exception:
        sc = headers.get("Set-Cookie")
        if sc:
            vals = [sc]
    if not vals:
        return
    d = JAR.setdefault(host, {})
    for sc in vals:
        first = sc.split(";")[0]
        if "=" in first:
            n, v = first.split("=", 1)
            d[n.strip()] = v.strip()


def build_multipart(mp, boundary):
    """mp = {filename, content_type, content(str), field(默认 file)}"""
    field = mp.get("field", "file")
    body = ("--%s\r\nContent-Disposition: form-data; name=\"%s\"; filename=\"%s\"\r\n"
            "Content-Type: %s\r\n\r\n%s\r\n--%s--\r\n" % (
                boundary, field, mp["filename"], mp["content_type"],
                mp["content"], boundary))
    return body.encode("utf-8", "surrogateescape")


def one(t):
    url = t["url"]
    host = host_of(url)
    method = t.get("method", "GET").upper()
    hdr = {"User-Agent": UA}
    hdr.update(t.get("headers") or {})
    if t.get("jar"):
        ck = jar_get(host)
        if ck:
            old = hdr.get("Cookie", "")
            joiner = "; " if old else ""
            hdr["Cookie"] = old + joiner + "; ".join(
                "%s=%s" % kv for kv in ck.items())
    data = None
    if t.get("multipart"):
        bnd = t.get("boundary", "----i605b")
        data = build_multipart(t["multipart"], bnd)
        hdr.setdefault("Content-Type", "multipart/form-data; boundary=%s" % bnd)
    else:
        body = t.get("body")
        if body is not None:
            if isinstance(body, str):
                data = body.encode("utf-8", "surrogateescape")
            else:
                data = json.dumps(body, separators=(",", ":")).encode("utf-8")
                hdr.setdefault("Content-Type", "application/json")
    timeout = float(t.get("timeout", 25))
    t0 = time.time()
    rec = {"name": t.get("name", url), "method": method, "url": url,
           "sent_cookie": bool(hdr.get("Cookie"))}
    opener = OPENER_F if t.get("follow") else OPENER_NR
    try:
        req = urllib.request.Request(url, data=data, headers=hdr, method=method)
        r = opener.open(req, timeout=timeout)
        raw = r.read()
        rec["status"] = r.status
        rec["resp_headers"] = dict(r.headers)
        rec["final_url"] = r.geturl()
        jar_store(host_of(r.geturl()), r.headers)
        jar_store(host, r.headers)
    except urllib.error.HTTPError as e:
        raw = e.read()
        rec["status"] = e.code
        rec["resp_headers"] = dict(e.headers)
        jar_store(host, e.headers)
    except Exception as e:
        rec["error"] = "%s: %s" % (type(e).__name__, str(e)[:200])
        rec["sec"] = round(time.time() - t0, 2)
        return rec
    rec["sec"] = round(time.time() - t0, 2)
    rec["size"] = len(raw)
    rec["body"] = raw[:t.get("max_bytes", 4000)].decode("utf-8", "replace")
    rec["jar_after"] = json.dumps(JAR, ensure_ascii=False)[:1200]
    return rec


def main():
    with open("reqs605.json") as f:
        spec = json.load(f)
    out = {"nonce": spec.get("nonce"), "ts": int(time.time()), "results": []}
    for t in spec.get("tasks", []):
        out["results"].append(one(t))
        time.sleep(float(t.get("sleep", 0.3)))
    with open("i605resp.json", "w") as f:
        json.dump(out, f, ensure_ascii=False)
    print("done", len(out["results"]))


main()
