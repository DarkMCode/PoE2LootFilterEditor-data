#!/usr/bin/env python3
# PoE2LootFilterEditor — © DarkMCode — www.darkmcode.com
"""Construit la base d'objets de PoE2LootFilterEditor à partir de RePoE, et la liste des objets renommés.

Lancé toutes les heures par la tâche GitHub .github/workflows/update-items.yml. À chaque passage, seul le
numéro de version publié par RePoE est lu. S'il est plus récent que celui de la base publiée (ou si la base
est d'un format plus ancien), les fichiers RePoE sont téléchargés et convertis, puis publiés :
  - poe2_items.json : la base d'objets, au format lu par le logiciel ;
  - version.json : {"version", "format"} de la base, lu par le logiciel pour savoir s'il doit la télécharger ;
  - renamed_items.json : {ancien nom: nouveau nom}. Un objet renommé garde le même identifiant RePoE : les
    renommages sont trouvés en comparant l'ancienne et la nouvelle base, et ajoutés à la liste sans jamais
    en retirer. Une suite de renommages (A → B puis B → C) donne A → C.

Si RePoE change le format de ses fichiers, c'est la fonction convert() à adapter : la correction profite à
tous les utilisateurs, sans nouvelle version du logiciel. En cas d'échec, rien n'est écrit.

Utilisation : python3 scripts/build_items.py  (dans le dossier du dépôt)
"""

import json
import re
import sys
import urllib.request

SITE = "https://repoe-fork.github.io/poe2/"
USER_AGENT = "PoE2LootFilterEditor-data/1.0 (+https://www.darkmcode.com; contact@darkmcode.com)"
ITEMS_PATH = "poe2_items.json"
VERSION_PATH = "version.json"
RENAMED_PATH = "renamed_items.json"
# Format de la base : le logiciel refait toute base d'un format plus ancien.
FORMAT = 2
# États RePoE gardés dans la base (un filtre peut les nommer) mais jamais proposés dans le logiciel.
EXCLUDED_STATES = ["unreleased", "legacy"]
# Classes héritées de PoE 1 et entrées internes, jamais incluses.
SKIP_CLASSES = ["Archnemesis Mods", "Blueprints", "Contracts", "ConventionTreasure", "Delve Socketable Currency",
                "Delve Stackable Socketable Currency", "GiftBox", "Heist Brooches", "Heist Cloaks", "Heist Gear",
                "Heist Targets", "Heist Tools", "Hidden Items", "Incursion Items", "Memories", "Microtransactions",
                "Pantheon Souls", "Pieces", "PinnacleKey_OLD", "Sentinels", "UncutReservationGem_OLD",
                "UncutSkillGem_OLD", "UncutSupportGem_OLD"]
# Rangement des classes dans l'interface du logiciel (noms traduits par le logiciel).
GROUPS = [
    ["Monnaies", ["Stackable Currency", "Currency", "Coin", "Omen", "Incubators", "Wombgifts"]],
    ["Armes à une main", ["One Hand Swords", "One Hand Axes", "One Hand Maces", "Daggers", "Claws", "Spears", "Flails", "Wands", "Sceptres", "Traps"]],
    ["Armes à deux mains", ["Two Hand Swords", "Two Hand Axes", "Two Hand Maces", "Quarterstaves", "Bows", "Crossbows", "Staves", "Talismans", "Fishing Rods"]],
    ["Armures", ["Body Armours", "Helmets", "Gloves", "Boots"]],
    ["Boucliers & secondaires", ["Tower Shields", "Crest Shields", "Targes", "Bucklers", "Foci", "Quivers"]],
    ["Bijoux", ["Amulets", "Rings", "Belts", "Jewels"]],
    ["Flacons & charmes", ["Life Flasks", "Mana Flasks", "Charms"]],
    ["Gemmes", ["Uncut Skill Gems", "Uncut Support Gems", "Uncut Spirit Gems", "Skill Gems", "Meta Skill Gem", "Support Gems"]],
    ["Socketables", ["Augment", "Transcendent Arm", "Transcendent Leg"]],
    ["Atlas & fin de jeu", ["Waystones", "Tablet", "Map Fragments", "Misc Map Items", "Breachstones", "Vault Keys", "Pinnacle Keys", "Atlas Upgrade Items", "Expedition Logbook", "Expedition Logbooks"]],
    ["Épreuves", ["Relics", "Sanctified Relics", "Trial Coins", "Inscribed Ultimatum"]],
    ["Quêtes & divers", ["Quest Items", "Instance Local Items", "Divination Cards"]],
]
# Stats de base gardées pour chaque objet.
STATS = ["armour", "evasion", "energy_shield", "block", "stack_size", "physical_damage_min",
         "physical_damage_max", "attack_time", "critical_strike_chance", "range"]
UNCUT_LEVEL = re.compile(r" \(Level \d+\)$")
VERSION_RE = re.compile(r"version\s+([0-9]+(?:\.[0-9]+)+)")


def download(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=120) as resp:
        if resp.status != 200:
            raise RuntimeError(f"réponse {resp.status} pour {url}")
        return resp.read().decode("utf-8")


def read_json(path: str):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def write_json(path: str, data) -> None:
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"))


# PoE2LootFilterEditor — © DarkMCode — www.darkmcode.com
def version_of(label: str) -> str:
    """« PoE2 1.0.0.5.3 (RePoE) » → « 1.0.0.5.3 »."""
    m = re.search(r"([0-9]+(?:\.[0-9]+)+)", label or "")
    return m.group(1) if m else ""


def newer(a: str, b: str) -> bool:
    """Vrai si la version a est plus récente que b (comparaison nombre par nombre)."""
    pa = [int(x) for x in a.split(".")] if a else []
    pb = [int(x) for x in b.split(".")] if b else []
    n = max(len(pa), len(pb))
    pa += [0] * (n - len(pa))
    pb += [0] * (n - len(pb))
    return pa > pb


def number(v, default: int) -> int:
    return int(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else default


def convert(base: dict, classes: dict, version: str) -> dict:
    """Conversion RePoE → base du logiciel."""
    out: dict = {}
    seen = set()
    for item_id, v in base.items():
        if not isinstance(v, dict):
            continue
        name = str(v.get("name") or "")
        if not name or "DNT" in name or "UNUSED" in name or "{0}" in name:
            continue
        # « Uncut Skill Gem (Level 3) » s'appelle « Uncut Skill Gem » dans un filtre (niveau via GemLevel) ;
        # les autres noms avec « (Level N) » sont gardés tels quels (ils existent ainsi dans le jeu).
      
        # if name.startswith("Uncut "):
            # name = UNCUT_LEVEL.sub("", name)
      
        rs = str(v.get("release_state") or "")
        ic = str(v.get("item_class", ""))
        cinfo = classes.get(ic, {})
        cls = str(cinfo["name"]) if isinstance(cinfo, dict) and cinfo.get("name") else ic
        key = (name, cls)
        if cls in SKIP_CLASSES or key in seen:
            continue
        seen.add(key)
        e = {"id": str(item_id), "n": name, "c": cls, "dl": number(v.get("drop_level"), 0),
             "w": number(v.get("inventory_width"), 1), "h": number(v.get("inventory_height"), 1)}
        props = v.get("properties")
        st = {}
        if isinstance(props, dict):
            for k in STATS:
                if k in props:
                    val = props[k]
                    if isinstance(val, dict):
                        val = val.get("max", val.get("min"))
                    if isinstance(val, (int, float)) and not isinstance(val, bool):
                        st[k] = val
        if st:
            e["s"] = st
        if rs in EXCLUDED_STATES:
            e["rs"] = rs
        out.setdefault(cls, []).append(e)
    for c in out:
        out[c].sort(key=lambda a: (a["dl"], a["n"]))
    grouped = set()
    groups = []
    for g_name, g_classes in GROUPS:
        grouped.update(g_classes)
        groups.append({"name": g_name, "classes": [c for c in g_classes if c in out]})
    others = sorted(c for c in out if c not in grouped)
    if others:
        groups.append({"name": "Autres classes du jeu", "classes": others})
    return {"version": f"PoE2 {version} (RePoE)", "format": FORMAT, "groups": groups, "items": out}


def find_renames(old_db, new_db: dict, renamed: dict) -> int:
    """Ajoute à renamed les objets renommés entre l'ancienne et la nouvelle base ; renvoie leur nombre."""
    if not isinstance(old_db, dict):
        return 0
    old_names = {}
    for entries in old_db.get("items", {}).values():
        for e in entries:
            if "id" in e:
                old_names[str(e["id"])] = str(e["n"])
    count = 0
    for entries in new_db["items"].values():
        for e in entries:
            old = old_names.get(str(e["id"]), "")
            new = str(e["n"])
            if old and old != new and renamed.get(old) != new:
                # Les renommages qui menaient à l'ancien nom mènent maintenant au nouveau.
                for k in list(renamed):
                    if renamed[k] == old:
                        renamed[k] = new
                renamed[old] = new
                renamed.pop(new, None)
                count += 1
    return count


def main() -> int:
    try:
        page = download(SITE)
        m = VERSION_RE.search(page)
        if not m:
            raise RuntimeError("version de RePoE introuvable")
        remote = m.group(1)
        current = read_json(VERSION_PATH) or {}
        old_db = read_json(ITEMS_PATH)
        #if (int(current.get("format", 0)) >= FORMAT and isinstance(old_db, dict)
        #        and not newer(remote, version_of(str(current.get("version", ""))))):
        #    print(f"Base déjà à jour (RePoE {remote}).")
        #    return 0

        # Toujours reconstruire la base, même si RePoE n'a pas changé.
        print(f"Reconstruction forcée de la base (RePoE {remote}).")
      
        classes = json.loads(download(SITE + "item_classes.min.json"))
        base = json.loads(download(SITE + "base_items.min.json"))
        if not isinstance(base, dict) or not isinstance(classes, dict):
            raise RuntimeError("fichiers RePoE illisibles")
        db = convert(base, classes, remote)
        if sum(len(v) for v in db["items"].values()) < 1000:
            raise RuntimeError("base incomplète : format de RePoE probablement changé")
    except Exception as e:  # noqa: BLE001 — tout échec laisse la dernière base publiée en place
        print(f"Échec de la mise à jour de la base : {e}", file=sys.stderr)
        return 1
    renamed = read_json(RENAMED_PATH)
    if not isinstance(renamed, dict):
        renamed = {}
    found = find_renames(old_db, db, renamed)
    write_json(ITEMS_PATH, db)
    write_json(VERSION_PATH, {"version": db["version"], "format": FORMAT})
    write_json(RENAMED_PATH, dict(sorted(renamed.items())))
    total = sum(len(v) for v in db["items"].values())
    print(f"Base publiée : {db['version']}, {total} objets, {found} objet(s) renommé(s).")
    return 0


if __name__ == "__main__":
    sys.exit(main())

# PoE2LootFilterEditor — © DarkMCode — www.darkmcode.com
