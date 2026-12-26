# -*- coding: utf-8 -*-
"""Pan provider abstraction: share-link detection, token, tree, signed URL.

Only the API layer is abstracted — the chunked download / resume / pacing engine
stays completely provider-agnostic. Quark and UC share the same clouddrive API
family; UC's business host is `pc-api.uc.cn` (not `drive.uc.cn`, which serves the
SPA HTML), and its requests carry `pr=UCBrowser` + `Origin: https://drive.uc.cn`.
"""
import json
import re
import urllib.error
import urllib.parse
import urllib.request

PAN_QUARK = "quark"
PAN_UC = "uc"

SHARE_RE = re.compile(
    r"(?:https?://)?(pan\.quark\.cn|drive\.uc\.cn|fast\.uc\.cn)/s/([0-9a-zA-Z]+)")

UC_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
         "Chrome/124.0.0.0 Safari/537.36 UCBrowser/13.4")
MGR_COOKIE = ""


class PanError(Exception):
    pass


def detect_link(text: str):
    """Return (pan, pwd_id, passcode) from a share URL or pasted share blob."""
    t = (text or "").strip()
    m = SHARE_RE.search(t)
    if not m:
        raise PanError("没有识别到夸克 / UC 分享链接（pan.quark.cn/s/… 或 drive.uc.cn/s/…）")
    host, pwd_id = m.group(1).lower(), m.group(2)
    pan = PAN_QUARK if "quark" in host else PAN_UC
    passcode = ""
    m2 = re.search(r"[?&]pwd=([A-Za-z0-9]+)", t)
    if m2:
        passcode = m2.group(1)
    else:
        m3 = re.search(r"(?:提取码|密码|口令)\s*[:：=]?\s*([A-Za-z0-9]{4,8})", t)
        if m3:
            passcode = m3.group(1)
    return pan, pwd_id, passcode


def extract_segments(text: str):
    """Split a pasted blob containing multiple share links into [text segments]."""
    ms = list(SHARE_RE.finditer(text or ""))
    if not ms:
        return [text.strip()] if (text or "").strip() else []
    out = []
    for i, m in enumerate(ms):
        end = ms[i + 1].start() if i + 1 < len(ms) else len(text)
        seg = text[m.start():end].strip()
        if seg:
            out.append(seg)
    return out


class BaseProvider:
    pan = ""
    label = ""

    def token(self, pwd_id, passcode=""):
        raise NotImplementedError

    def detail(self, pwd_id, stoken, pdir_fid="0", page=1, size=100):
        raise NotImplementedError

    def sign(self, pwd_id, stoken, fid, fid_token):
        raise NotImplementedError

    def build_tree(self, pwd_id, stoken, max_dirs=120, max_depth=8):
        """Concurrent walk returning the same shape as engine.build_tree:
        a top-level list of nodes with fid_token / relpath / pdir_fid / children.
        (Must be a list: the frontend calls .filter() on parsed.tree directly.)"""
        import threading
        import time
        from concurrent.futures import ThreadPoolExecutor
        from engine import _is_dir

        stats = {"dirs": 0, "files": 0, "size": 0, "truncated": False}
        lock = threading.Lock()

        def list_all(pdir_fid):
            items, page = [], 1
            while True:
                lst, total = self.detail(pwd_id, stoken, pdir_fid, page)
                items.extend(lst)
                if page * len(lst) >= total or not lst:
                    break
                page += 1
                time.sleep(0.03)
            return items

        def walk(pdir_fid, relpath, depth):
            nodes = []
            for it in list_all(pdir_fid):
                fid = it.get("fid") or ""
                if not fid:
                    continue
                name = it.get("file_name") or it.get("name") or "?"
                path = (relpath + "/" + name) if relpath else name
                is_d = _is_dir(it)
                mtime = it.get("updated_at") or it.get("created_at") or 0
                ft = it.get("share_fid_token") or it.get("fid_token") or ""
                if is_d:
                    nodes.append({"fid": fid, "name": name, "dir": True, "size": 0,
                                  "mtime": mtime, "fid_token": ft, "relpath": path,
                                  "pdir_fid": pdir_fid, "children": []})
                else:
                    sz = int(it.get("size") or 0)
                    nodes.append({"fid": fid, "name": name, "dir": False, "size": sz,
                                  "mtime": mtime, "fid_token": ft, "relpath": path,
                                  "pdir_fid": pdir_fid})
                    with lock:
                        stats["files"] += 1
                        stats["size"] += sz
            dirs = [n for n in nodes if n["dir"]]
            if dirs and depth < max_depth:
                with lock:
                    allowed = max(0, max_dirs - stats["dirs"])
                    take = dirs[:allowed]
                    stats["dirs"] += len(take)
                    if len(dirs) > allowed:
                        stats["truncated"] = True
                if take:
                    with ThreadPoolExecutor(max_workers=min(8, len(take))) as ex:
                        futs = {ex.submit(walk, n["fid"], n["relpath"], depth + 1): n for n in take}
                        for fut, n in futs.items():
                            try:
                                n["children"] = fut.result()
                            except Exception as e:
                                n["children"] = []
                                n["error"] = str(e)[:120]
                for n in dirs[len(take):]:
                    n["truncated"] = True
            return nodes

        return walk("0", "", 0), stats

    def find_fid_token(self, pwd_id, stoken, pdir_fid, fid):
        if not pdir_fid:
            return ""
        page = 1
        while True:
            lst, total = self.detail(pwd_id, stoken, pdir_fid, page)
            for it in lst:
                if it.get("fid") == fid:
                    return it.get("share_fid_token") or ""
            if page * len(lst) >= total or not lst:
                return ""
            page += 1

    def download_headers(self, cookie=""):
        return {}


class QuarkProvider(BaseProvider):
    pan, label = PAN_QUARK, "夸克网盘"

    def token(self, pwd_id, passcode=""):
        from engine import quark_token
        return quark_token(pwd_id, passcode)

    def detail(self, pwd_id, stoken, pdir_fid="0", page=1, size=100):
        from engine import quark_detail
        return quark_detail(pwd_id, stoken, pdir_fid, page, size)

    def sign(self, pwd_id, stoken, fid, fid_token):
        from engine import quark_sign
        return quark_sign(pwd_id, stoken, fid, fid_token)

    def find_fid_token(self, pwd_id, stoken, pdir_fid, fid):
        from engine import find_fid_token
        return find_fid_token(pwd_id, stoken, pdir_fid, fid)

    def build_tree(self, pwd_id, stoken, max_dirs=80, max_depth=6):
        from engine import build_tree
        return build_tree(pwd_id, stoken, max_dirs, max_depth)


class UCProvider(BaseProvider):
    pan, label = PAN_UC, "UC 网盘"
    API_ROOT = "https://pc-api.uc.cn/1/clouddrive"
    H5_ROOT = "https://drive.uc.cn/1/clouddrive"
    ORIGIN = "https://drive.uc.cn"

    def _headers(self, cookie=""):
        h = {
            "User-Agent": UC_UA,
            "Content-Type": "application/json;charset=UTF-8",
            "Origin": self.ORIGIN,
            "Referer": self.ORIGIN + "/",
            "Accept": "application/json, text/plain, */*",
        }
        if cookie:
            h["Cookie"] = cookie
            m = re.search(r"(?:^|;\s*)ctoken=([^;]+)", cookie)
            if m:
                h["x-csrf-token"] = m.group(1)
        return h

    def _json(self, url, method="GET", body=None, cookie="", timeout=25):
        data = json.dumps(body).encode("utf-8") if body is not None else None
        req = urllib.request.Request(url, data=data, headers=self._headers(cookie), method=method)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read().decode("utf-8", "replace"))
        except urllib.error.HTTPError as e:
            try:
                txt = e.read().decode("utf-8", "replace")[:200]
            except Exception:
                txt = ""
            raise PanError("UC HTTP %s %s" % (e.code, txt))
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            raise PanError("UC 网络请求失败：%s（请检查网络或系统代理设置）" % (getattr(e, "reason", None) or e,))

    def _cookie(self):
        return MGR_COOKIE

    def token(self, pwd_id, passcode=""):
        j = self._json(self.API_ROOT + "/share/sharepage/token?pr=UCBrowser&fr=pc", "POST",
                       {"pwd_id": pwd_id, "passcode": passcode or ""}, self._cookie())
        if j.get("code") != 0:
            raise PanError(j.get("message") or j.get("msg") or "UC token 失败 code=%s" % j.get("code"))
        d = j.get("data") or {}
        return {"stoken": d.get("stoken") or "",
                "title": d.get("title") or "",
                "author": (d.get("author") or {}).get("nick_name") or ""}

    def detail(self, pwd_id, stoken, pdir_fid="0", page=1, size=100):
        qs = urllib.parse.urlencode({
            "pr": "UCBrowser", "fr": "pc", "pwd_id": pwd_id, "stoken": stoken,
            "pdir_fid": pdir_fid, "force": "0", "_page": page, "_size": size,
            "_fetch_banner": "1", "_fetch_share": "1", "_fetch_total": "1",
            "_sort": "file_type:asc,file_name:asc",
        })
        j = self._json(self.API_ROOT + "/share/sharepage/detail?" + qs, cookie=self._cookie())
        if j.get("code") != 0:
            raise PanError(j.get("message") or j.get("msg") or "UC detail 失败 code=%s" % j.get("code"))
        data = j.get("data") or {}
        meta = j.get("metadata") or data.get("metadata") or {}
        return data.get("list") or [], int(meta.get("_total") or 0)

    def sign(self, pwd_id, stoken, fid, fid_token):
        ck = self._cookie()
        # Guest & member share download: GET rich_text/preview on pc-api.uc.cn (pr=UCBrowser, fr=pc).
        # NOTE: host must be pc-api.uc.cn — drive.uc.cn serves the SPA HTML, not JSON.
        qs = urllib.parse.urlencode({
            "fid": fid, "fid_token": fid_token or "", "fr": "pc", "pr": "UCBrowser",
            "pwd_id": pwd_id, "stoken": stoken,
        })
        try:
            j = self._json(self.API_ROOT + "/share/sharepage/rich_text/preview?" + qs, cookie=ck)
            if j.get("code") == 0:
                url = (j.get("data") or {}).get("download_url")
                if url:
                    return url
            last_msg = j.get("message") or j.get("msg") or ("code=%s" % j.get("code"))
        except Exception as e:
            last_msg = str(e)

        # Fallback only for logged-in users (guest /file/download rejects non-image files
        # with 401 "require login [pc web guest only allows single image]").
        if ck:
            try:
                j = self._json(self.API_ROOT + "/file/download?pr=UCBrowser&fr=pc", "POST", {
                    "pwd_id": pwd_id, "stoken": stoken,
                    "fids": [fid], "fids_token": [fid_token or ""], "to_pdir_fid": "0",
                }, ck)
                d = j.get("data") or {}
                if isinstance(d, list) and d:
                    url = d[0].get("download_url") or d[0].get("url")
                    if url:
                        return url
                url = (d.get("download_url") or d.get("url")) if isinstance(d, dict) else ""
                if url:
                    return url
                last_msg = j.get("message") or j.get("msg") or last_msg
            except Exception as e:
                last_msg = str(e)
        raise PanError("UC 签直链失败：%s" % (last_msg or "未知错误"))

    def download_headers(self, cookie=""):
        h = {"Referer": self.ORIGIN + "/", "User-Agent": UC_UA}
        if cookie:
            h["Cookie"] = cookie
        return h


_PROVIDERS = {PAN_QUARK: QuarkProvider(), PAN_UC: UCProvider()}


def provider_for(pan: str):
    return _PROVIDERS.get(pan or PAN_QUARK, _PROVIDERS[PAN_QUARK])


def set_uc_cookie(cookie: str):
    global MGR_COOKIE
    MGR_COOKIE = (cookie or "").strip()
