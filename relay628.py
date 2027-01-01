#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""i628 relay（GA runner 侧）：读 reqs628.json -> 顺序执行 -> 写 i628resp.json
支持 GET/POST/PUT/PATCH、自定义头、multipart（任意额外字段 + 单文件）、follow 可选、保留响应头原文。"""
import base64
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


OPENER_NR = urllib.request.build_opener(urllib.request.HTTPSHandler(context=CTX), NoRedirect())
OPENER_F = urllib.request.build_opener(urllib.request.HTTPSHandler(context=CTX))


def build_multipart(mp, boundary):
    out = []
    for k, v in (mp.get("fields") or []):
        out.append(("--%s\r\nContent-Disposition: form-data; name=\"%s\"\r\n\r\n%s\r\n" % (
            boundary, k, v)).encode("utf-8", "surrogateescape"))
    f = mp.get("file")
    if f:
        if f.get("content_b64"):
            fc = base64.b64decode(f["content_b64"])
        else:
            fc = f["content"].encode("utf-8", "surrogateescape")
        out.append((
            "--%s\r\nContent-Disposition: form-data; name=\"%s\"; filename=\"%s\"\r\n"
            "Content-Type: %s\r\n\r\n" % (
                boundary, f.get("field", "file"), f["filename"],
                f.get("content_type", "application/octet-stream"))).encode("utf-8"))
        out.append(fc)
        out.append(b"\r\n")
    out.append(("--%s--\r\n" % boundary).encode())
    return b"".join(out)


def one(t):
    url = t["url"]
    method = t.get("method", "GET").upper()
    hdr = {"User-Agent": UA}
    hdr.update(t.get("headers") or {})
    data = None
    if t.get("multipart"):
        bnd = t.get("boundary", "----i628b")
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
    rec = {"name": t.get("name", url), "method": method, "url": url}
    opener = OPENER_F if t.get("follow") else OPENER_NR
    try:
        req = urllib.request.Request(url, data=data, headers=hdr, method=method)
        r = opener.open(req, timeout=timeout)
        raw = r.read()
        rec["status"] = r.status
        rec["resp_headers"] = dict(r.headers)
        rec["final_url"] = r.geturl()
    except urllib.error.HTTPError as e:
        raw = e.read()
        rec["status"] = e.code
        rec["resp_headers"] = dict(e.headers)
    except Exception as e:
        rec["error"] = "%s: %s" % (type(e).__name__, str(e)[:200])
        rec["sec"] = round(time.time() - t0, 2)
        return rec
    rec["sec"] = round(time.time() - t0, 2)
    rec["size"] = len(raw)
    rec["body"] = raw[:t.get("max_bytes", 4000)].decode("utf-8", "replace")
    return rec


def main():
    with open("reqs628.json") as f:
        spec = json.load(f)
    out = {"nonce": spec.get("nonce"), "ts": int(time.time()), "results": []}
    for t in spec.get("tasks", []):
        out["results"].append(one(t))
        time.sleep(float(t.get("sleep", 0.3)))
    with open("i628resp.json", "w") as f:
        json.dump(out, f, ensure_ascii=False)
    print("done", len(out["results"]))


main()
