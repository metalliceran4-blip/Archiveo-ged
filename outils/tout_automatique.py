# -*- coding: utf-8 -*-
"""Archiveo - TOUT AUTOMATIQUE, de A a Z : compte GitHub, depot, publication, installateur Windows, suivi de la compilation GitHub et JOURNAL complet.

Lance par ARCHIVEO_TOUT_AUTOMATIQUE.bat. Journal : Journal_Automatique/Tout_Automatique_AAAA-MM-JJ_HHMMSS.log (+ Tout_Automatique_dernier.log).
Options : --sans-installateur  --sans-github  --sans-suivi  --sans-publication-directe
"""
import datetime
import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
import time
import traceback
import urllib.request
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LOGDIR = ROOT / "Journal_Automatique"
sys.path.insert(0, str(Path(__file__).resolve().parent))
import github_setup as gs  # noqa: E402

ATTENTE_GITHUB_MAX = 30 * 60        # secondes d'attente de la compilation GitHub
PAS_ATTENTE = 30
ETAT = {}
RESULTATS = []


def est_windows():
    return os.name == "nt"


def ouvrir_ok():
    return os.environ.get("ARCHIVEO_SANS_OUVERTURE") != "1"


# ------------------------------------------------------------------ journal
class Journal:
    def __init__(self):
        LOGDIR.mkdir(exist_ok=True)
        self.path = LOGDIR / f"Tout_Automatique_{datetime.datetime.now():%Y-%m-%d_%H%M%S}.log"
        self.f = open(self.path, "w", encoding="utf-8-sig", buffering=1)
        self.console = sys.__stdout__

    def brut(self, texte):
        try:
            self.console.write(texte)
            self.console.flush()
        except Exception:
            pass
        try:
            self.f.write(texte)
        except Exception:
            pass

    def ecrire(self, msg, niveau="INFO"):
        for l in str(msg).splitlines() or [""]:
            self.brut(f"[{datetime.datetime.now():%H:%M:%S}] [{niveau}] {l}\n")

    def fermer(self):
        try:
            self.f.close()
            shutil.copyfile(self.path, LOGDIR / "Tout_Automatique_dernier.log")
        except Exception:
            pass


class Tee:
    """Redirige les print() des autres modules vers la console ET le journal."""
    def __init__(self, j):
        self.j = j

    def write(self, s):
        if s:
            self.j.brut(s)
        return len(s or "")

    def flush(self):
        pass


J = None


def info(msg):
    J.ecrire(msg, "INFO")


def avertit(msg):
    J.ecrire(msg, "AVERTISSEMENT")


def erreur(msg):
    J.ecrire(msg, "ERREUR")


def encodage_sortie():
    if est_windows():
        try:
            "".encode("oem")
            return "oem"
        except LookupError:
            pass
    return "utf-8"


def lancer(cmd, env=None, cwd=None, interactif=False):
    """Execute une commande en l'enregistrant dans le journal (commande, sortie, code retour). Retourne (code, sortie)."""
    info("$ " + " ".join(str(c) for c in cmd))
    t0 = time.time()
    if interactif:
        r = subprocess.run([str(c) for c in cmd], cwd=cwd or ROOT, env=env)
        info(f"code retour {r.returncode} ({time.time() - t0:.0f} s) ; la sortie de cette commande interactive s'affiche seulement dans la console")
        return r.returncode, ""
    p = subprocess.Popen([str(c) for c in cmd], cwd=cwd or ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, text=True, encoding=encodage_sortie(), errors="replace")
    sortie = []
    for ligne in p.stdout:
        ligne = ligne.rstrip()
        if ligne:
            J.brut("    " + ligne + "\n")
            sortie.append(ligne)
    p.wait()
    info(f"code retour {p.returncode} ({time.time() - t0:.0f} s)")
    return p.returncode, "\n".join(sortie)


def installer_journalise(sh_origine):
    """Enveloppe github_setup.sh : chaque commande git / gh passe par le journal."""
    def sh(*cmd, check=True, interactif=False):
        info("$ " + " ".join(str(c) for c in cmd))
        try:
            r = sh_origine(*cmd, check=check, interactif=interactif)
        except SystemExit as e:
            erreur(str(e).strip())
            raise
        if not interactif:
            res = r[1] if isinstance(r, tuple) else r
            code = f" (code {r[0]})" if isinstance(r, tuple) else ""
            if res:
                J.brut("    " + str(res).replace("\n", "\n    ") + "\n")
            if code:
                info(f"retour{code}")
        return r
    return sh


# ------------------------------------------------------------------ etapes
def etape(nom, fn):
    info("")
    info("=" * 64)
    info(f"ETAPE : {nom}")
    info("=" * 64)
    t0 = time.time()
    try:
        detail = fn() or ""
        RESULTATS.append((nom, True, detail, time.time() - t0))
        info(f"OK : {nom}" + (f" - {detail}" if detail else "") + f" ({time.time() - t0:.0f} s)")
        return True
    except BaseException as e:           # noqa: B902 (SystemExit de github_setup inclus)
        if isinstance(e, KeyboardInterrupt):
            raise
        msg = str(e).strip() or e.__class__.__name__
        RESULTATS.append((nom, False, msg.splitlines()[0][:200], time.time() - t0))
        erreur(f"ECHEC : {nom} - {msg}")
        if not isinstance(e, SystemExit):
            J.brut(traceback.format_exc())
        return False


def ajouter_chemins():
    for liste in gs.CHEMINS.values():
        for p in liste:
            if Path(p).exists() and p not in os.environ.get("PATH", ""):
                os.environ["PATH"] = p + os.pathsep + os.environ.get("PATH", "")


def installer_winget(ident):
    if not shutil.which("winget"):
        raise RuntimeError(f"winget est absent : installez {ident} à la main (https://winget.run/pkg/{ident.replace('.', '/')}).")
    lancer(["winget", "install", "--id", ident, "-e", "--silent", "--accept-package-agreements", "--accept-source-agreements"])
    ajouter_chemins()


def trouver_iscc():
    for var in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA"):
        base = os.environ.get(var)
        if base:
            for sub in ("Inno Setup 6", "Programs/Inno Setup 6"):
                p = Path(base) / sub / "ISCC.exe"
                if p.exists():
                    return p
    return None


def e_environnement():
    info(f"Date : {datetime.datetime.now():%d/%m/%Y %H:%M:%S}")
    info(f"Systeme : {platform.platform()}")
    info(f"Python : {sys.version.split()[0]} ({sys.executable})")
    info(f"Dossier : {ROOT}")
    info(f"Version d'Archiveo : {gs.version()}")
    try:
        urllib.request.urlopen(urllib.request.Request("https://github.com", method="HEAD"), timeout=15)
        info("Connexion a github.com : OK")
    except Exception as e:
        raise RuntimeError(f"github.com est injoignable ({e}) : vérifiez la connexion Internet.")
    return f"version {gs.version()}"


def e_outils():
    ajouter_chemins()
    for nom in ("git", "gh"):
        if not shutil.which(nom):
            info(f"{nom} absent : installation automatique")
            installer_winget(gs.WINGET[nom])
        if not shutil.which(nom):
            raise RuntimeError(f"{nom} n'a pas pu être installé automatiquement.")
        lancer([nom, "--version"])
    if est_windows():
        if not trouver_iscc():
            info("Inno Setup absent : installation automatique")
            installer_winget("JRSoftware.InnoSetup")
        iscc = trouver_iscc()
        if not iscc:
            raise RuntimeError("Inno Setup n'a pas pu être installé automatiquement (https://jrsoftware.org/isdl.php).")
        info(f"Inno Setup : {iscc}")
    return "git, GitHub CLI, Inno Setup"


def e_compte():
    ok_, scopes = gs.token_scopes()
    info(f"Connexion GitHub existante : {'oui' if ok_ else 'non'} ; autorisations : {scopes or 'inconnues'}")
    if ok_ and (not scopes or "workflow" in scopes):
        info("Deja connecte a GitHub (autorisation workflow presente).")
    else:
        info("Connexion a GitHub : un code va s'afficher ; appuyez sur Entree, saisissez le code dans la page qui s'ouvre et autorisez (autorisation « workflow » incluse).")
        info("Pas encore de compte GitHub ? La page de connexion propose « Create an account » (gratuit).")
        try:
            gs.ensure_login()
        except SystemExit:
            avertit("Connexion impossible. Ouverture de la page de creation de compte GitHub ; creez le compte puis revenez ici.")
            if ouvrir_ok():
                webbrowser.open("https://github.com/signup")
                input("Appuyez sur Entree quand votre compte est cree... ")
            gs.ensure_login()
    gs.sh("gh", "auth", "setup-git", check=False)
    login = gs.sh("gh", "api", "user", "--jq", ".login")
    if not login:
        raise RuntimeError("Compte GitHub introuvable apres connexion.")
    ETAT["login"] = login
    return f"compte {login}"


def e_depot():
    if gs.has_git_repo() and gs.remote_url():
        try: slug, ver, envoye = gs.envoyer()
        except SystemExit as e:
            if "workflow" in str(e).lower(): raise RuntimeError("GitHub refuse l'envoi des fichiers de publication (autorisation « workflow » manquante). Relancez ce fichier : l'autorisation sera demandée.")
            raise
        ETAT["envoye"] = envoye
        detail = f"{slug} (version {ver}, " + ("envoyée" if envoye else "déjà publiée") + ")"
    else:
        slug = gs.deposer(ETAT["login"])
        ETAT["envoye"] = True
        detail = f"{slug} créé et envoyé"
    ETAT["sha"] = gs.sh("git", "rev-parse", "HEAD")
    ETAT["slug"] = slug
    code, wfl = gs.sh("gh", "workflow", "list", "--repo", slug, check=False)
    if code == 0 and "Publier une version" not in wfl:
        raise RuntimeError("Le workflow « Publier une version » est absent du dépôt GitHub (fichier .github/workflows/release.yml non reçu) : l'autorisation « workflow » manquait probablement. Relancez ce fichier : elle sera demandée.")
    ETAT["version"] = gs.version()
    info(f"Depot : https://github.com/{slug}")
    info(f"Telechargements : https://github.com/{slug}/releases")
    info(f"Page publique : https://{slug.split('/')[0]}.github.io/{slug.split('/')[1]}/")
    info(f"Adresse des mises a jour integree au logiciel : https://github.com/{slug}/releases/latest/download/update.json")
    return detail


def e_installateur():
    if not est_windows():
        raise RuntimeError("La compilation de l'installateur n'est possible que sous Windows.")
    ver = gs.version()
    env = dict(os.environ, NOPAUSE="1", PYTHONUTF8="1")
    code, _ = lancer(["cmd", "/c", str(ROOT / "build_exe.bat")], env=env)
    exe = ROOT / "Archiveo_Application" / "Archiveo.exe"
    if code != 0 or not exe.exists():
        raise RuntimeError("La compilation d'Archiveo (build_exe.bat) a échoué : voir les messages ci-dessus dans ce journal.")
    info(f"Archiveo.exe : {exe} ({exe.stat().st_size / 1048576:.1f} Mo)")
    iscc = trouver_iscc()
    if not iscc:
        installer_winget("JRSoftware.InnoSetup")
        iscc = trouver_iscc()
    if not iscc:
        raise RuntimeError("Inno Setup introuvable.")
    code, _ = lancer([iscc, "/Qp", f"/DMyVersion={ver}", str(ROOT / "installer.iss")])
    setup = ROOT / "installateur" / f"Archiveo_Setup_{ver}.exe"
    if code != 0 or not setup.exists():
        raise RuntimeError("Inno Setup n'a pas produit l'installateur : voir les messages ci-dessus.")
    h = hashlib.sha256(setup.read_bytes()).hexdigest()
    info(f"Installateur : {setup}")
    info(f"Taille : {setup.stat().st_size / 1048576:.1f} Mo ; SHA-256 : {h}")
    ETAT["installateur"] = setup
    return f"{setup.name} ({setup.stat().st_size / 1048576:.0f} Mo)"


def e_publication_directe():
    """Publie la release DEPUIS CE PC (sans attendre ni dependre de GitHub Actions) : paquet de mise a jour (ZIP + update.json) et installateur construits ici, envoyes avec « gh release ».
    La compilation GitHub reste un filet de securite : elle ne remplace pas une release deja publiee."""
    slug, ver, sha = ETAT.get("slug"), ETAT.get("version", gs.version()), ETAT.get("sha")
    if not slug:
        raise RuntimeError("Aucun dépôt GitHub (étape précédente en échec).")
    exe = ROOT / "Archiveo_Application" / "Archiveo.exe"
    if not exe.exists():
        raise RuntimeError("Archiveo.exe n'a pas été compilé sur ce PC : rien à publier.")
    base = f"https://github.com/{slug}/releases/download/v{ver}"
    code, _ = lancer([sys.executable, str(ROOT / "outils" / "creer_mise_a_jour.py"), base])
    zip_, man = ROOT / "publication" / f"Archiveo_{ver}.zip", ROOT / "publication" / "update.json"
    if code != 0 or not zip_.exists() or not man.exists():
        raise RuntimeError("Le paquet de mise à jour n'a pas pu être créé : voir les messages ci-dessus.")
    notes = ROOT / "release_notes.md"
    code, _ = lancer([sys.executable, str(ROOT / "outils" / "notes_version.py"), str(notes)])
    if code != 0 or not notes.exists():
        notes.write_text(f"Archiveo {ver}\n", encoding="utf-8")
    fichiers = [zip_, man]
    setup = ROOT / "installateur" / f"Archiveo_Setup_{ver}.exe"
    if setup.exists():
        fichiers.append(setup)
    sums = ROOT / "publication" / "SHA256SUMS.txt"
    sums.write_text("".join(f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.name}\n" for p in fichiers), encoding="ascii")
    fichiers.append(sums)
    info("Fichiers publiés : " + ", ".join(f"{p.name} ({p.stat().st_size / 1048576:.1f} Mo)" for p in fichiers))
    tag = f"v{ver}"
    existe, _ = gs.sh("gh", "release", "view", tag, "--repo", slug, check=False)
    if existe == 0:
        info(f"La release {tag} existe déjà : les fichiers sont remplacés.")
        gs.sh("gh", "release", "upload", tag, *[str(p) for p in fichiers], "--clobber", "--repo", slug)
        gs.sh("gh", "release", "edit", tag, "--draft=false", "--latest", "--repo", slug)
    else:
        cmd = ["gh", "release", "create", tag, *[str(p) for p in fichiers], "--repo", slug, "--title", f"Archiveo {ver}", "--notes-file", str(notes), "--latest"]
        if sha:
            cmd += ["--target", sha]
        gs.sh(*cmd)
    gs.sh("gh", "release", "edit", tag, "--draft=false", "--prerelease=false", "--latest", "--repo", slug, check=False)     # « Latest » doit pointer sur CETTE version
    url_maj = f"https://github.com/{slug}/releases/latest/download/update.json"
    man_en_ligne, derniere = None, ""
    for essai in range(12):
        if essai == 4:
            info("L'adresse « latest » n'annonce pas encore cette version : « Latest » est réaffirmé sur la release.")
            gs.sh("gh", "release", "edit", tag, "--latest", "--repo", slug, check=False)
        try:
            with urllib.request.urlopen(urllib.request.Request(url_maj, headers={"User-Agent": "Archiveo-publication"}), timeout=30) as r:
                man_en_ligne = json.loads(r.read().decode("utf-8-sig"))
            if str(man_en_ligne.get("version")) == ver:
                break
            derniere = f"version en ligne : {man_en_ligne.get('version')}"
        except Exception as e:
            derniere = str(e)
        time.sleep(1 if os.environ.get("ARCHIVEO_TEST") else 10)
    if not man_en_ligne or str(man_en_ligne.get("version")) != ver:
        raise RuntimeError(f"La release est envoyée mais l'adresse des mises à jour ne montre pas encore la version {ver} ({derniere}) : {url_maj}. Le dépôt est-il public ?")
    ETAT["publie_direct"] = True
    info(f"Adresse des mises a jour accessible : {url_maj} (version {man_en_ligne.get('version')})")
    info(f"Release publiee : https://github.com/{slug}/releases/tag/{tag}")
    return f"release {tag} publiée depuis ce PC"


def dernier_run(slug, sha=None):
    """Compilation GitHub du dernier envoi (meme empreinte de commit) ; a defaut, la plus recente."""
    code, out = gs.sh("gh", "run", "list", "--repo", slug, "--workflow", "release.yml", "--limit", "10", "--json", "databaseId,status,conclusion,url,displayTitle,headBranch,headSha", check=False)
    if code != 0 or not out:
        return None
    try:
        runs = json.loads(out)
    except ValueError:
        return None
    if sha:
        for r in runs:
            if r.get("headSha") == sha:
                return r
        return None
    return runs[0] if runs else None


def e_suivi_github():
    slug = ETAT.get("slug")
    if not slug:
        raise RuntimeError("Aucun depot GitHub (étape précédente en échec).")
    t0 = time.time()
    sha = ETAT.get("sha") if ETAT.get("envoye") else None
    if not sha:
        info("Rien de nouveau envoye : suivi de la derniere compilation existante.")
    run = None
    while time.time() - t0 < 120 and not run:
        run = dernier_run(slug, sha)
        if not run:
            time.sleep(10 if not os.environ.get("ARCHIVEO_TEST") else 1)
    if not run:
        if ETAT.get("publie_direct"):
            avertit("GitHub n'a lancé aucune compilation, mais la release a été publiée depuis ce PC : les mises à jour fonctionnent.")
            return "aucune compilation GitHub (release publiée depuis ce PC)"
        raise RuntimeError("GitHub n'a lancé aucune compilation pour cet envoi (onglet Actions du dépôt à vérifier).")
    dernier = None
    while True:
        run = dernier_run(slug, sha) or run
        etat = f"{run['status']}/{run.get('conclusion') or '-'}"
        if etat != dernier:
            info(f"Compilation GitHub : {etat} - {run.get('displayTitle', '')} - {run.get('url', '')}")
            dernier = etat
        if run["status"] == "completed":
            break
        if time.time() - t0 > ATTENTE_GITHUB_MAX:
            avertit("Compilation GitHub encore en cours : le suivi s'arrete ici, elle continue sur GitHub.")
            return "encore en cours (voir l'onglet Actions)"
        time.sleep(PAS_ATTENTE)
    if run.get("conclusion") != "success":
        code, out = gs.sh("gh", "run", "view", str(run["databaseId"]), "--repo", slug, "--log-failed", check=False)
        info("Extrait du journal GitHub des etapes en echec (dernieres lignes) :")
        J.brut("    " + "\n    ".join(out.splitlines()[-120:]) + "\n")
        if ETAT.get("publie_direct"):
            avertit(f"La compilation GitHub a échoué ({run.get('conclusion')}) mais la release est déjà publiée depuis ce PC : les mises à jour fonctionnent. Détail de l'échec GitHub : {run.get('url')}")
            return "release publiée depuis ce PC (compilation GitHub en échec : voir le journal)"
        raise RuntimeError(f"La compilation GitHub a échoué ({run.get('conclusion')}) : {run.get('url')}")
    ver = ETAT.get("version", gs.version())
    url_maj = f"https://github.com/{slug}/releases/latest/download/update.json"
    try:
        with urllib.request.urlopen(urllib.request.Request(url_maj, headers={"User-Agent": "Archiveo-publication"}), timeout=30) as r:
            man = json.loads(r.read().decode("utf-8-sig"))
        info(f"Adresse des mises a jour accessible : {url_maj} (version {man.get('version')})")
    except Exception as e:
        raise RuntimeError(f"La release existe mais l'adresse des mises à jour ne répond pas ({e}) : {url_maj}. Le dépôt est-il public ? (Settings > Danger Zone > Change visibility)")
    info(f"Release publiee : https://github.com/{slug}/releases/tag/v{ver}")
    info(f"Installateur en ligne : https://github.com/{slug}/releases/latest/download/Archiveo_Setup_{ver}.exe")
    return f"release v{ver} publiée"


# ------------------------------------------------------------------ principal
def main():
    global J
    J = Journal()
    sys.stdout = Tee(J)
    sys.stderr = Tee(J)
    gs.sh = installer_journalise(gs.sh)
    args = set(sys.argv[1:])
    info("ARCHIVEO - TOUT AUTOMATIQUE (compte, depot, installateur)")
    info(f"Journal : {J.path}")
    info("Duree : 20 a 60 minutes la premiere fois (compilation). Ne fermez pas cette fenetre ; la seule action demandee est l'autorisation GitHub dans le navigateur.")
    ok_env = etape("Environnement et connexion Internet", e_environnement)
    ok_outils = ok_env and etape("Outils (Git, GitHub CLI, Inno Setup)", e_outils)
    if "--sans-github" not in args:
        ok_compte = ok_outils and etape("Compte GitHub (connexion)", e_compte)
        ok_depot = ok_compte and etape("Depot GitHub et publication", e_depot)
    else:
        ok_depot = False
    ok_inst = False
    if "--sans-installateur" not in args and ok_outils:
        ok_inst = etape("Installateur Windows (compilation locale)", e_installateur)
    if ok_inst and ok_depot and "--sans-github" not in args and "--sans-publication-directe" not in args:
        etape("Publication de la release depuis ce PC", e_publication_directe)
    if "--sans-github" not in args and "--sans-suivi" not in args and ok_depot:
        etape("Compilation et release sur GitHub", e_suivi_github)

    tout_ok = all(r[1] for r in RESULTATS)
    info("")
    info("=" * 64)
    info("RESUME")
    info("=" * 64)
    for nom, ok, detail, dur in RESULTATS:
        info(f"{'[OK]    ' if ok else '[ECHEC] '}{nom}" + (f" : {detail}" if detail else "") + f" ({dur:.0f} s)")
    if ETAT.get("slug"):
        info(f"Depot : https://github.com/{ETAT['slug']}")
    if ETAT.get("installateur"):
        info(f"Installateur local : {ETAT['installateur']}")
    info(f"Journal : {J.path}")
    info("TERMINE SANS ERREUR" if tout_ok else "TERMINE AVEC DES ERREURS : le journal ci-dessus contient le detail ; envoyez-le pour correction.")
    sys.stdout, sys.stderr = sys.__stdout__, sys.__stderr__
    J.fermer()
    if ouvrir_ok() and est_windows():
        try:
            if ETAT.get("installateur") and tout_ok:
                os.startfile(str(ETAT["installateur"].parent))
            if not tout_ok:
                os.startfile(str(LOGDIR / "Tout_Automatique_dernier.log"))
        except Exception:
            pass
    return 0 if tout_ok else 1


if __name__ == "__main__":
    sys.exit(main())
