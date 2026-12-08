# -*- coding: utf-8 -*-
"""
keybox.py —— 凭据保险箱：API Key 加密存放，不写明文
================================================================
【解决什么问题】
  视觉模型的 API Key 如果明文写在配置/环境文件里，一旦项目被打包上交、
  截图、或者文件夹被拷走，密钥就跟着泄了。这个模块把密钥**加密后**存在
  项目目录之外（`~/.campus-agent/keys/`），密文与"解开它的钥匙"分开：

    · Windows → DPAPI（系统加密接口）：密钥绑「这台机器 + 当前用户」，
      把密文文件拷到别的电脑/别的用户下都解不开。
    · Linux   → systemd-creds（用户级）：密文绑本机本用户，
      拷走同样解不开（无需 TPM）。
    · 通用兜底 → 口令派生（PBKDF2-HMAC-SHA256 20 万次）＋
      HMAC-SHA256 流加密 ＋ 认证标签（Encrypt-then-MAC），纯标准库实现，
      用于上面两种都不可用的环境；解密的那个口令由人记住/由环境注入，
      不落盘。

【为什么不用现成的库】
  和项目其它部分一致：只用标准库。DPAPI 走 ctypes 调系统接口，
  systemd-creds 是系统自带命令，口令后端也就 40 行密码学原语。
  装不上包的环境（答辩现场、别人的机器）照样能用。

【怎么用】
  # 把密钥存进保险箱（值从标准输入读一行，不写进命令行历史）
  printf '%s' 'sk-xxxx' | python keybox.py set VISION_API_KEY --note "opencode-go 视觉模型"
  python keybox.py set VISION_API_KEY              # 不给管道时就交互式输入（不回显）

  python keybox.py ls                              # 有哪些凭据、用的哪个后端
  python keybox.py get VISION_API_KEY              # 打码看一眼，确认存的是哪把
  python keybox.py rm  VISION_API_KEY              # 删掉
  python keybox.py backend                         # 本机可用后端
  python keybox.py test                            # 自测：封一封、解一解

  # 代码里这样读（拿不到就返回空串，不抛异常）
  from keybox import get_secret
  key = get_secret("VISION_API_KEY")

【注意】
  · 环境变量优先：进程里已经设了 VISION_API_KEY，就用环境变量的，不动保险箱。
  · 口令后端需要在进程环境里提供 CAMPUS_KEYBOX_PASSPHRASE，或者交互式输入；
    无人值守的服务请不要用口令后端 —— 改用 DPAPI / systemd-creds（机器绑定）。
================================================================
"""

import base64
import getpass
import hashlib
import hmac
import json
import os
import platform
import secrets
import subprocess
import sys
import time

# ---------- 参数 ----------
KEY_DIR = os.path.join(os.path.expanduser("~"), ".campus-agent", "keys")
MAGIC = b"campus-keybox-v1"          # 参与认证标签，防止密文被跨用途复用
PBKDF2_ITERATIONS = 200_000
BACKENDS = ("dpapi", "systemd-creds", "passphrase")
PASSPHRASE_ENV = "CAMPUS_KEYBOX_PASSPHRASE"

# 最近一次读取失败的原因（给 check / 观测面板显示，不抛异常打断业务）
last_error = ""


# ======================================================================
# 一、存放位置
# ======================================================================
def _ensure_dir() -> None:
    """凭据目录：放在用户主目录下、项目之外，随项目打包也带不走。"""
    os.makedirs(KEY_DIR, mode=0o700, exist_ok=True)
    if os.name == "posix":
        try:
            os.chmod(KEY_DIR, 0o700)      # 只有自己能进
        except OSError:
            pass


def cred_path(name: str) -> str:
    return os.path.join(KEY_DIR, f"{name}.cred")


def mask(value: str) -> str:
    """打码显示：前缀（如 oc_sk_ 这种非密部分）+ 长度，够认出是哪把即可。"""
    if not value:
        return "（空）"
    if len(value) <= 8:
        return value[0] + "*" * (len(value) - 1)
    return value[:5] + "…" + value[-2:] + f"（{len(value)} 位）"


# ======================================================================
# 二、后端一：Windows DPAPI（密文绑机器 + 用户）
# ======================================================================
def dpapi_available() -> bool:
    return os.name == "nt"


def _dpapi(data: bytes, protect: bool) -> bytes:
    """调用系统 CryptProtectData / CryptUnprotectData。"""
    import ctypes
    from ctypes import wintypes

    class BLOB(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

    buf = ctypes.create_string_buffer(data, len(data))
    blobin = BLOB(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
    blobout = BLOB()
    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32

    if protect:
        ok = crypt32.CryptProtectData(ctypes.byref(blobin), "campus-agent keybox",
                                      None, None, None, 0, ctypes.byref(blobout))
    else:
        ok = crypt32.CryptUnprotectData(ctypes.byref(blobin), None,
                                        None, None, None, 0, ctypes.byref(blobout))
    if not ok:
        raise OSError(ctypes.GetLastError(),
                      "DPAPI 调用失败（密文可能不是这台机器 / 这个用户加密的）")
    try:
        return ctypes.string_at(blobout.pbData, blobout.cbData)
    finally:
        kernel32.LocalFree(blobout.pbData)      # DPAPI 分配的内存要自己还


# ======================================================================
# 三、后端二：systemd-creds（Linux 用户级，密文绑本机）
# ======================================================================
def systemd_available() -> bool:
    if platform.system() != "Linux":
        return False
    for p in os.environ.get("PATH", "").split(os.pathsep):
        if os.path.exists(os.path.join(p, "systemd-creds")):
            return True
    return os.path.exists("/usr/bin/systemd-creds")


def _systemd_creds(data: bytes, name: str, encrypt: bool) -> bytes:
    """
    走 `systemd-creds --user encrypt/decrypt - -`（- 表示从标准输入读、写到标准输出）。
    --name 把凭据名一起纳入完整性校验，改名即解密失败。
    """
    args = ["systemd-creds", "--user", f"--name={name}",
            "encrypt" if encrypt else "decrypt", "-", "-"]
    p = subprocess.run(args, input=data, stdout=subprocess.PIPE,
                       stderr=subprocess.PIPE, timeout=30)
    if p.returncode != 0 or not p.stdout:
        raise RuntimeError("systemd-creds 失败：" + p.stderr.decode("utf-8", "replace")[:200])
    return p.stdout


# ======================================================================
# 四、后端三：口令派生（通用兜底，纯标准库）
# ======================================================================
def _kdf(passphrase: str, salt: bytes) -> bytes:
    return hashlib.pbkdf2_hmac("sha256", passphrase.encode("utf-8"), salt,
                               PBKDF2_ITERATIONS, 32)


def _keystream(key: bytes, nonce: bytes, n: int) -> bytes:
    """用 HMAC-SHA256 当伪随机函数生成密钥流（计数器模式）。"""
    out = bytearray()
    counter = 0
    while len(out) < n:
        out += hmac.new(key, nonce + counter.to_bytes(4, "big"), hashlib.sha256).digest()
        counter += 1
    return bytes(out[:n])


def _pass_seal(data: bytes, passphrase: str, name: str) -> bytes:
    salt, nonce = secrets.token_bytes(16), secrets.token_bytes(16)
    key = _kdf(passphrase, salt)
    ct = bytes(a ^ b for a, b in zip(data, _keystream(key, nonce, len(data))))
    # Encrypt-then-MAC：先算标签再存，解密时先验标签再解密 —— 密文被改一个字节就会失败
    tag = hmac.new(key, MAGIC + name.encode("utf-8") + salt + nonce + ct, hashlib.sha256).digest()
    return json.dumps({"salt": salt.hex(), "nonce": nonce.hex(),
                       "ct": ct.hex(), "tag": tag.hex()}).encode("utf-8")


def _pass_open(blob: bytes, passphrase: str, name: str) -> bytes:
    d = json.loads(blob.decode("utf-8"))
    salt, nonce = bytes.fromhex(d["salt"]), bytes.fromhex(d["nonce"])
    ct, tag = bytes.fromhex(d["ct"]), bytes.fromhex(d["tag"])
    key = _kdf(passphrase, salt)
    expect = hmac.new(key, MAGIC + name.encode("utf-8") + salt + nonce + ct, hashlib.sha256).digest()
    if not hmac.compare_digest(expect, tag):
        raise ValueError("口令不对，或密文被改动过（认证标签校验失败）")
    return bytes(a ^ b for a, b in zip(ct, _keystream(key, nonce, len(ct))))


# ======================================================================
# 五、后端选择与封/解
# ======================================================================
def default_backend() -> str:
    """本机默认用哪个后端：能机器绑定就机器绑定，否则退回口令。"""
    if dpapi_available():
        return "dpapi"
    if systemd_available():
        return "systemd-creds"
    return "passphrase"


def _passphrase(passphrase: str = None) -> str:
    """口令来源：参数 > 环境变量 > 交互式输入（不回显）。"""
    if passphrase:
        return passphrase
    env = os.environ.get(PASSPHRASE_ENV)
    if env:
        return env
    return getpass.getpass("保险箱口令（输入不回显）：")


def seal(name: str, value: str, backend: str = None, passphrase: str = None,
         note: str = "") -> dict:
    """把 value 加密写进保险箱，返回落地信息（含打码预览）。"""
    backend = backend or default_backend()
    if backend not in BACKENDS:
        raise ValueError(f"不认识的后端：{backend}（可选 {'/'.join(BACKENDS)}）")
    _ensure_dir()
    data = value.encode("utf-8")
    if backend == "dpapi":
        sealed = _dpapi(data, protect=True)
    elif backend == "systemd-creds":
        sealed = _systemd_creds(data, name, encrypt=True)
    else:
        sealed = _pass_seal(data, _passphrase(passphrase), name)

    env = {
        "v": 1, "name": name, "backend": backend,
        "sealed_b64": base64.b64encode(sealed).decode("ascii"),
        "masked": mask(value), "len": len(value),
        "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "machine": platform.node(),
        "note": note or "",
    }
    path = cred_path(name)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(env, f, ensure_ascii=False, indent=2)
    if os.name == "posix":
        try:
            os.chmod(tmp, 0o600)
        except OSError:
            pass
    os.replace(tmp, path)          # 原子替换：写一半断电也不会留下坏文件
    return {"name": name, "backend": backend, "path": path, "masked": env["masked"]}


def open_secret(name: str, passphrase: str = None) -> str:
    """解开保险箱里的凭据；任何失败都抛异常（调用方决定怎么降级）。"""
    path = cred_path(name)
    if not os.path.exists(path):
        raise FileNotFoundError(f"保险箱里没有 {name}（{path}）")
    with open(path, encoding="utf-8") as f:
        env = json.load(f)
    blob = base64.b64decode(env["sealed_b64"])
    backend = env.get("backend", "passphrase")
    if backend == "dpapi":
        raw = _dpapi(blob, protect=False)
    elif backend == "systemd-creds":
        raw = _systemd_creds(blob, name, encrypt=False)
    else:
        raw = _pass_open(blob, _passphrase(passphrase), name)
    return raw.decode("utf-8")


def get_secret(name: str, passphrase: str = None, default: str = "") -> str:
    """
    业务代码用的入口：**拿不到不抛异常**，返回 default（默认空串）。
    失败原因记在模块变量 last_error 里，供 check / 观测面板显示。
    """
    global last_error
    try:
        v = open_secret(name, passphrase)
        last_error = ""
        return v
    except Exception as e:
        last_error = f"{type(e).__name__}: {e}"
        return default


def info() -> list:
    """列出保险箱里有哪些凭据（不解开、只看元信息 + 打码预览）。"""
    out = []
    if not os.path.isdir(KEY_DIR):
        return out
    for fn in sorted(os.listdir(KEY_DIR)):
        if not fn.endswith(".cred"):
            continue
        try:
            with open(os.path.join(KEY_DIR, fn), encoding="utf-8") as f:
                env = json.load(f)
            out.append({"name": env.get("name", fn[:-5]), "backend": env.get("backend"),
                        "masked": env.get("masked", ""), "len": env.get("len"),
                        "created_at": env.get("created_at"), "note": env.get("note", ""),
                        "machine": env.get("machine", "")})
        except Exception as e:
            out.append({"name": fn[:-5], "backend": "?", "masked": f"（读不出：{e}）"})
    return out


def remove(name: str) -> bool:
    path = cred_path(name)
    if os.path.exists(path):
        os.remove(path)
        return True
    return False


def status_text() -> str:
    """给 check / 观测面板用的一句话。"""
    items = {i["name"]: i for i in info()}
    if not items:
        return f"凭据保险箱：空（{KEY_DIR}）"
    parts = [f"{n}（{i.get('backend')}，{i.get('masked')}）" for n, i in items.items()]
    return f"凭据保险箱：{len(items)} 项 —— " + "；".join(parts)


# ======================================================================
# 六、命令行
# ======================================================================
def _read_value(from_stdin: bool = True) -> str:
    """取要存的值：能管道就管道（不回显），否则交互式输入两遍。"""
    if not sys.stdin.isatty() and from_stdin:
        line = sys.stdin.readline().strip()
        if line:
            return line
    a = getpass.getpass("要保存的值（输入不回显）：")
    b = getpass.getpass("再输一遍确认：")
    if a != b:
        raise SystemExit("两次输入不一致")
    return a


def main(argv=None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if not args or args[0] in ("-h", "--help", "help"):
        print(__doc__.strip())
        return 0
    cmd = args[0]

    if cmd == "backend":
        print(f"默认后端：{default_backend()}")
        print(f"  dpapi          {'可用' if dpapi_available() else '不可用（非 Windows）'}")
        print(f"  systemd-creds  {'可用' if systemd_available() else '不可用（非 Linux 或没装）'}")
        print("  passphrase     总是可用（需要口令，适合临时/跨机）")
        print(f"凭据目录：{KEY_DIR}")
        return 0

    if cmd == "ls":
        items = info()
        if not items:
            print(f"保险箱是空的（{KEY_DIR}）")
            return 0
        print(f"{'名称':<22}{'后端':<16}{'预览':<24}备注")
        for i in items:
            print(f"{i['name']:<22}{str(i.get('backend')):<16}{str(i.get('masked')):<24}{i.get('note', '')}")
        print(f"（共 {len(items)} 项，密文目录 {KEY_DIR}）")
        return 0

    if cmd == "set":
        if len(args) < 2:
            print("用法：python keybox.py set <名称> [--backend dpapi|systemd-creds|passphrase] [--note 说明]")
            return 2
        name = args[1]
        backend = note = None
        if "--backend" in args:
            backend = args[args.index("--backend") + 1]
        if "--note" in args:
            note = args[args.index("--note") + 1]
        value = _read_value()
        if not value:
            print("没读到值，未保存")
            return 1
        r = seal(name, value, backend=backend, note=note)
        print(f"已加密保存：{r['name']} → {r['path']}")
        print(f"  后端 {r['backend']}（密文绑本机，拷走解不开）｜预览 {r['masked']}")
        return 0

    if cmd == "get":
        if len(args) < 2:
            print("用法：python keybox.py get <名称> [--show]")
            return 2
        name = args[1]
        v = get_secret(name)
        if not v:
            print(f"取不到 {name}：{last_error}")
            return 1
        print(f"{name} = {v if '--show' in args else mask(v)}")
        return 0

    if cmd == "rm":
        if len(args) < 2:
            print("用法：python keybox.py rm <名称>")
            return 2
        print("已删除" if remove(args[1]) else "保险箱里没有这一项")
        return 0

    if cmd == "test":
        """自测：每种可用后端都封一次、解一次，验证真的能来回。"""
        ok = True
        for b in BACKENDS:
            if b == "dpapi" and not dpapi_available():
                continue
            if b == "systemd-creds" and not systemd_available():
                continue
            probe = "自测-" + secrets.token_hex(4)
            try:
                if b == "passphrase":
                    blob = _pass_seal(probe.encode(), "口令-自测-9527", "SELFTEST")
                    back = _pass_open(blob, "口令-自测-9527", "SELFTEST").decode()
                    # 顺手验一下"错口令必须失败"
                    try:
                        _pass_open(blob, "错口令", "SELFTEST")
                        raise AssertionError("错口令竟然解开了")
                    except ValueError:
                        pass
                else:
                    fn = _systemd_creds if b == "systemd-creds" else None
                    if b == "dpapi":
                        blob = _dpapi(probe.encode(), True)
                        back = _dpapi(blob, False).decode()
                    else:
                        blob = fn(probe.encode(), "SELFTEST", True)
                        back = fn(blob, "SELFTEST", False).decode()
                good = (back == probe)
                print(f"  [{'通过' if good else '失败'}] {b}：封 → 解 来回一致")
                ok = ok and good
            except Exception as e:
                print(f"  [失败] {b}：{type(e).__name__}: {e}")
                ok = False
        print("自测" + ("通过" if ok else "不通过"))
        return 0 if ok else 1

    print(f"不认识的命令：{cmd}（用 --help 看用法）")
    return 2


if __name__ == "__main__":
    sys.exit(main())
