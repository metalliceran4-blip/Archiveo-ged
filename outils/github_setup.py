# -*- coding: utf-8 -*-
"""Archiveo - hébergement et publication GitHub entièrement automatiques (aucune question).

  python outils/github_setup.py             première fois : installe Git et GitHub CLI si besoin, vous connecte à GitHub (une autorisation
                                            dans le navigateur), crée le dépôt public « Archiveo », règle ses permissions, active la page de
                                            téléchargement et envoie tout. GitHub compile et publie seul.
  python outils/github_setup.py --publier   ensuite : envoie les changements ; si la version est déjà publiée, le numéro est augmenté seul.
"""
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NOMS_DEPOT = ("Archiveo", "Archiveo-app", "Archiveo-ged")
DESCRIPTION = "Archiveo - GED personnelle Windows : classement automatique, OCR, durées de conservation, échéances"


def sh(*cmd, check=True, interactif=False):
    """Execute une commande dans le dossier du logiciel ; interactif=True : le terminal reste branche (connexion GitHub)."""
    if interactif:
        r = subprocess.run(cmd, cwd=ROOT)
        out = ""
    else:
        r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
        out = (r.stdout or "").strip()
    if check and r.returncode != 0:
        err = "" if interactif else (r.stderr or r.stdout or "").strip()
        raise SystemExit(f"\nERREUR : {' '.join(cmd)}\n{err}")
    return out if check else (r.returncode, out)


def version():
    return re.search(r'APP_VERSION\s*=\s*"([^"]+)"', (ROOT / "core.py").read_text(encoding="utf-8")).group(1)


def next_version(v):
    """12.6 -> 12.7 ; 12.6.1 -> 12.6.2"""
    parts = v.split(".")
    parts[-1] = str(int(parts[-1]) + 1)
    return ".".join(parts)


def repo_slug(url):
    m = re.search(r"github\.com[:/]+([^/]+/[^/.]+?)(?:\.git)?$", url or "")
    return m.group(1) if m else ""


def remote_url():
    code, out = sh("git", "remote", "get-url", "origin", check=False)
    return out if code == 0 else ""


def has_git_repo():
    return (ROOT / ".git").exists()


# ----- outils installes automatiquement (Windows : winget)
CHEMINS = {"git": [r"C:\Program Files\Git\cmd", r"C:\Program Files (x86)\Git\cmd"], "gh": [r"C:\Program Files\GitHub CLI", r"C:\Program Files (x86)\GitHub CLI"]}
WINGET = {"git": "Git.Git", "gh": "GitHub.cli"}


def ensure_tool(nom):
    if shutil.which(nom):
        return
    if os.name == "nt" and shutil.which("winget"):
        print(f"Installation automatique de {nom} (winget, gratuit)...")
        subprocess.run(["winget", "install", "--id", WINGET[nom], "-e", "--silent", "--accept-package-agreements", "--accept-source-agreements"])
        for p in CHEMINS[nom]:
            if Path(p).exists():
                os.environ["PATH"] = p + os.pathsep + os.environ.get("PATH", "")
    if not shutil.which(nom):
        raise SystemExit(f"{nom} n'a pas pu être installé automatiquement.\nInstallez-le : winget install --id {WINGET[nom]} -e   puis relancez ARCHIVEO_TOUT_AUTOMATIQUE.bat")


def token_scopes():
    """(connecte ?, autorisations du jeton) d'apres « gh auth status »."""
    r = subprocess.run(["gh", "auth", "status"], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
    txt = (r.stdout or "") + "\n" + (r.stderr or "")
    mm = re.search(r"Token scopes:\s*(.+)", txt)
    return r.returncode == 0, (mm.group(1) if mm else "")


def ensure_login():
    """Connexion a GitHub avec l'autorisation « workflow » (indispensable pour envoyer .github/workflows : sans elle GitHub refuse l'envoi ou n'execute rien)."""
    ok, scopes = token_scopes()
    if not ok:
        print("\nConnexion à GitHub : un code va s'afficher. Appuyez sur Entrée, puis saisissez ce code dans la page qui s'ouvre et autorisez.\n")
        sh("gh", "auth", "login", "-h", "github.com", "-p", "https", "-w", "--skip-ssh-key", "-s", "workflow", interactif=True)
    elif scopes and "workflow" not in scopes:
        print("\nLa connexion GitHub existante n'a pas l'autorisation « workflow » (nécessaire à la publication automatique) : une nouvelle autorisation est demandée.\n")
        sh("gh", "auth", "refresh", "-h", "github.com", "-s", "workflow", interactif=True)
    sh("gh", "auth", "setup-git", check=False)


def ensure_identity(login):
    code, nom = sh("git", "config", "--get", "user.name", check=False)
    if code != 0 or not nom:
        sh("git", "config", "user.name", login)
    code, mail = sh("git", "config", "--get", "user.email", check=False)
    if code != 0 or not mail:
        uid = sh("gh", "api", "user", "--jq", ".id")
        sh("git", "config", "user.email", f"{uid}+{login}@users.noreply.github.com")


def ecrire_adresse_mises_a_jour(slug):
    """assets/update_url.txt : adresse des mises a jour integree a TOUTE compilation (locale ou GitHub). Retourne True si le fichier a change."""
    p = ROOT / "assets" / "update_url.txt"
    p.parent.mkdir(exist_ok=True)
    url = f"https://github.com/{slug}/releases/latest/download/update.json\n"
    if p.exists() and p.read_text(encoding="utf-8-sig") == url:
        return False
    p.write_text(url, encoding="utf-8")
    return True


def commit_all(message):
    sh("git", "add", "-A")
    if not sh("git", "status", "--porcelain"):
        return False
    sh("git", "commit", "-m", message)
    return True


def choisir_depot(login):
    """Premier nom libre (ou depot vide existant) parmi Archiveo, Archiveo-app, Archiveo-ged. Retourne (nom, existe_deja_et_vide)."""
    for nom in NOMS_DEPOT:
        code, _ = sh("gh", "repo", "view", f"{login}/{nom}", check=False)
        if code != 0:
            return nom, False
        code, _ = sh("gh", "api", f"repos/{login}/{nom}/commits?per_page=1", check=False)
        if code != 0:               # dépôt vide : on le réutilise
            return nom, True
    raise SystemExit("Les noms Archiveo, Archiveo-app et Archiveo-ged sont déjà utilisés sur votre compte.")


def configurer_depot(slug, login, nom):
    """Permissions des workflows en lecture/écriture, Actions actives, page de téléchargement (GitHub Pages), description."""
    sh("gh", "api", "-X", "PUT", f"repos/{slug}/actions/permissions", "-F", "enabled=true", "-f", "allowed_actions=all", check=False)
    sh("gh", "api", "-X", "PUT", f"repos/{slug}/actions/permissions/workflow", "-f", "default_workflow_permissions=write", "-F", "can_approve_pull_request_reviews=false", check=False)
    sh("gh", "repo", "edit", slug, "--visibility", "public", "--accept-visibility-change-consequences", check=False)     # un depot reutilise peut etre prive : les mises a jour exigent un depot public
    sh("gh", "api", "-X", "POST", f"repos/{slug}/pages", "-f", "build_type=workflow", check=False)
    sh("gh", "repo", "edit", slug, "--description", DESCRIPTION, "--homepage", f"https://{login}.github.io/{nom}/", check=False)


def affiche_liens(slug):
    login, nom = slug.split("/")
    print(f"\n=== Archiveo est hébergé ===")
    print(f"Dépôt                : https://github.com/{slug}")
    print(f"Suivi de la compilation : https://github.com/{slug}/actions   (15 à 40 minutes)")
    print(f"Téléchargements      : https://github.com/{slug}/releases")
    print(f"Page publique        : https://{login}.github.io/{nom}/   (disponible après la première publication)")
    print("Ensuite, à chaque nouvelle version : double-clic sur ARCHIVEO_TOUT_AUTOMATIQUE.bat")


def deposer(login):
    """Cree (ou reutilise) le depot public, y envoie tout le code et regle le depot. Retourne le slug « compte/depot »."""
    if not has_git_repo():
        sh("git", "init", "-b", "main")
    ensure_identity(login)
    if remote_url():
        slug, vide = repo_slug(remote_url()), None
    else:
        nom, vide = choisir_depot(login)
        slug = f"{login}/{nom}"
    ecrire_adresse_mises_a_jour(slug)
    commit_all(f"Archiveo {version()} - première publication")
    sh("git", "branch", "-M", "main")
    if vide is None:
        sh("git", "push", "-u", "origin", "main")
    elif vide:
        sh("git", "remote", "add", "origin", f"https://github.com/{slug}.git")
        sh("git", "push", "-u", "origin", "main")
    else:
        sh("gh", "repo", "create", slug, "--public", "--description", DESCRIPTION, "--source", ".", "--remote", "origin", "--push")
    configurer_depot(slug, *slug.split("/"))
    return slug


def setup():
    ensure_tool("git")
    ensure_tool("gh")
    ensure_login()
    login = sh("gh", "api", "user", "--jq", ".login")
    affiche_liens(deposer(login))


def tag_existe(ver):
    code, _ = sh("git", "ls-remote", "--exit-code", "--tags", "origin", f"refs/tags/v{ver}", check=False)
    return code == 0


def envoyer():
    """Depot deja relie a GitHub : envoie les changements (numero de version augmente seul si deja publie). Retourne (slug, version, envoye)."""
    ver = version()
    slug = repo_slug(remote_url())
    if slug:
        ecrire_adresse_mises_a_jour(slug)
    changements = bool(sh("git", "status", "--porcelain"))
    if tag_existe(ver):
        if not changements:
            print(f"Rien de nouveau : la version {ver} est déjà publiée.")
            return slug, ver, False
        nouvelle = next_version(ver)
        subprocess.run([sys.executable, str(ROOT / "outils" / "changer_version.py"), nouvelle, "Mise à jour", "--auto"], cwd=ROOT)
        print(f"Version {ver} déjà publiée : numéro augmenté automatiquement -> {nouvelle}")
        ver = nouvelle
    commit_all(f"Archiveo {ver}")
    branche = sh("git", "rev-parse", "--abbrev-ref", "HEAD")
    sh("git", "push", "-u", "origin", branche)
    print(f"\nVersion {ver} envoyée. GitHub teste, compile et publie (15 à 40 minutes) ; le logiciel la proposera au démarrage.")
    if slug:
        print(f"Suivi : https://github.com/{slug}/actions")
    return slug, ver, True


def publier():
    ensure_tool("git")
    if not has_git_repo() or not remote_url():
        print("Première utilisation : mise en place automatique...")
        return setup()
    envoyer()


def adresse_seule():
    """Appele par build_exe.bat : ecrit assets/update_url.txt d'apres le depot GitHub de ce dossier (rien ne se passe sans depot). Ne pose aucune question."""
    try:
        slug = repo_slug(remote_url()) if (ROOT / ".git").exists() and shutil.which("git") else ""
    except Exception:
        slug = ""
    if slug:
        ecrire_adresse_mises_a_jour(slug)
        print(f"Adresse des mises a jour : https://github.com/{slug}/releases/latest/download/update.json")
    elif (ROOT / "assets" / "update_url.txt").exists():
        print("Adresse des mises a jour : assets/update_url.txt deja present")
    else:
        print("Adresse des mises a jour : non configuree (lancez ARCHIVEO_TOUT_AUTOMATIQUE.bat pour l'hebergement automatique)")


if __name__ == "__main__":
    if "--adresse" in sys.argv:
        adresse_seule()
    elif "--publier" in sys.argv:
        publier()
    else:
        setup()
