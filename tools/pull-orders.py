"""Pobiera archiwum zgłoszeń z formularzy (zamówienia cateringu, zapytania, rezerwacje) z hostingu OVH.

send.php dopisuje każde zgłoszenie do /home/yzudqhv/avocado-dane/zgloszenia-RRRR-MM.jsonl (poza katalogiem www).
Skrypt ściąga te pliki do archiwum-zgloszen/ (folder w .gitignore – dane osobowe, NIE commitować)
i wypisuje listę zamówień cateringu.

Hasło SFTP: zmienna AVOCADO_SFTP_PASS albo pytanie w terminalu.
Użycie:  python tools/pull-orders.py
"""
import getpass, json, os, stat
from pathlib import Path

import paramiko

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "archiwum-zgloszen"
HOST, PORT, USER = "ssh.cluster100.hosting.ovh.net", 22, "yzudqhv"
DIRS = ["avocado-dane", "avocado/_dane"]


def main():
    pw = os.environ.get("AVOCADO_SFTP_PASS") or getpass.getpass(f"Hasło SFTP dla {USER}@{HOST}: ")
    t = paramiko.Transport((HOST, PORT))
    try:
        t.connect(username=USER, password=pw)
    except paramiko.AuthenticationException:
        raise SystemExit("Złe hasło SFTP.")
    sftp = paramiko.SFTPClient.from_transport(t)
    OUT.mkdir(exist_ok=True)
    got = []
    for d in DIRS:
        try:
            entries = sftp.listdir_attr(d)
        except FileNotFoundError:
            continue
        for e in entries:
            if e.filename.endswith(".jsonl") and not stat.S_ISDIR(e.st_mode):
                dst = OUT / (d.replace("/", "_") + "_" + e.filename)
                sftp.get(f"{d}/{e.filename}", str(dst))
                got.append(dst)
    t.close()
    if not got:
        print("Brak archiwum na serwerze (jeszcze nikt nic nie wysłał po wdrożeniu).")
        return
    print(f"Pobrano {len(got)} plik(ów) do {OUT}\n")
    n = 0
    for f in sorted(got):
        for line in f.read_text(encoding="utf-8").splitlines():
            r = json.loads(line)
            if r.get("form") == "catering" or (r.get("dane") or {}).get("form") == "catering":
                n += 1
                print(f"{r['czas']}  {r.get('ref') or (r.get('dane') or {}).get('ref', '-'):<12}  {str(r.get('total') or '-'):>6} zł  "
                      f"{'PODEJRZANE ' if r.get('podejrzane') else ''}{r['status']}")
    print(f"\nZamówień cateringu w archiwum: {n}")


if __name__ == "__main__":
    main()
