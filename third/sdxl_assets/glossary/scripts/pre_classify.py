#!/usr/bin/env python3
"""
pre_classify.py — SDXL Glossary Pre-Classification Engine
=========================================================

Deterministic rule-based classifier for Danbooru tags → 11-category, 85-subcategory
closed taxonomy (taxonomy.json).

Architecture
------------
Execution order (matches reclassify_rules.md):
  0. Reviewed-entry guard — skip any tag marked reviewed in review_state.json
  1. D-class (exclusion list) — checked FIRST, prevents known false matches
  2. A-class (suffix matching) — longest-suffix-first
  3. B-class (prefix matching)
  4. C-class (exact matching) — OVERRIDES A/B results (human-curated)
  5. R-class (regex patterns) — structured cases like subject_count

Design philosophy (from reclassify_rules.md):
  确定性优先、零误伤 — determinism first, zero false positives.
  It is better to leave a tag as "other" than to misclassify it.

Usage
-----
  python pre_classify.py                  # Dry-run: classify "other" only, print report
  python pre_classify.py --apply          # Apply to tags.json (auto-backups first)
  python pre_classify.py --force          # Re-classify ALL unreviewed tags
  python pre_classify.py --force --apply  # Full re-classification + save
  python pre_classify.py --report         # Current classification stats
  python pre_classify.py --validate       # Taxonomy validation only
  python pre_classify.py --strict         # Core rules only (no EXTensions)
  python pre_classify.py --attribution    # Export rule-attribution report (CSV)

Dependencies: Python 3.8+ (stdlib only)
"""

import json
import re
import sys
import os
from collections import defaultdict
from copy import deepcopy
from datetime import datetime

# ============================================================================
# Paths
# ============================================================================
SCRIPT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TAGS_PATH = os.path.join(SCRIPT_DIR, "data", "tags.json")
TAXONOMY_PATH = os.path.join(SCRIPT_DIR, "data", "taxonomy.json")
REVIEW_STATE_PATH = os.path.join(SCRIPT_DIR, "data", "review_state.json")


# ============================================================================
# A-class: Suffix Matching Rules
# ============================================================================
# Format: (suffix, category, subcategory)
# subcategory="" → category only, subcategory needs manual assignment
# Sorted by suffix length DESC at runtime (longest match wins)
# Entries marked # EXT are extensions beyond the reclassify_rules.md core set;
# each EXT includes a derivation note.

A_CLASS_RAW = [
    # ── body ──
    ("_hair",               "body",     ""),
    ("_eyes",               "body",     ""),
    ("_ears",               "body",     "body_features"),
    ("_tail",               "body",     "body_features"),
    ("_wings",              "body",     "body_features"),
    ("_horns",              "body",     "body_features"),
    ("_skin",               "body",     "skin"),
    ("_breasts",            "body",     "breasts"),
    ("_boobs",              "body",     "breasts"),
    # EXT: 审计发现 arm_tattoo→body/skin, facial_tattoo→body/skin 等模式，_tattoo 后缀无歧义
    ("_tattoo",             "body",     "skin"),              # EXT

    # ── clothing: upper_body ──
    ("_shirt",              "clothing", "upper_body"),
    ("_blouse",             "clothing", "upper_body"),
    # EXT: _sweater→upper_body (black_sweater, blue_sweater, brown_sweater 审计样本, 无歧义)
    ("_sweater",            "clothing", "upper_body"),        # EXT
    # EXT: _tank_top→upper_body (black/white_tank_top 审计样本原错分 body/skin, 应为上装)
    ("_tank_top",           "clothing", "upper_body"),        # EXT

    # ── clothing: lower_body ──
    ("_pants",              "clothing", "lower_body"),
    ("_jeans",              "clothing", "lower_body"),
    ("_shorts",             "clothing", "lower_body"),
    ("_skirt",              "clothing", "lower_body"),

    # ── clothing: dress ──
    ("_dress",              "clothing", "dress"),
    # EXT: _kimono→dress (black/blue/green/pink/red_kimono 审计样本, 连身服装)
    ("_kimono",             "clothing", "dress"),             # EXT
    # EXT: _gown→dress (evening_gown, nightgown 审计样本, 连身裙装)
    ("_gown",               "clothing", "dress"),             # EXT

    # ── clothing: outerwear ──
    ("_coat",               "clothing", "outerwear"),
    ("_jacket",             "clothing", "outerwear"),
    # EXT: _cape→outerwear (black/blue/fur-trimmed_cape 审计样本, 外搭)
    ("_cape",               "clothing", "outerwear"),         # EXT
    # EXT: _cloak→outerwear (审计样本, 无歧义)
    ("_cloak",              "clothing", "outerwear"),         # EXT
    # EXT: _hoodie→outerwear (black_hoodie 审计样本, 外套)
    ("_hoodie",             "clothing", "outerwear"),         # EXT
    # EXT: _vest→outerwear (black/blue_vest 审计样本)
    ("_vest",               "clothing", "outerwear"),         # EXT
    # EXT: _cardigan→outerwear (brown_cardigan 审计样本)
    ("_cardigan",           "clothing", "outerwear"),         # EXT
    # EXT: _blazer→outerwear (审计样本, 无歧义)
    ("_blazer",             "clothing", "outerwear"),         # EXT

    # ── clothing: legwear ──
    ("_socks",              "clothing", "legwear"),
    ("_stockings",          "clothing", "legwear"),
    ("_thighhighs",         "clothing", "legwear"),
    # EXT: _pantyhose→legwear (black/brown/fishnet_pantyhose 审计样本)
    ("_pantyhose",          "clothing", "legwear"),           # EXT
    # EXT: _kneehighs→legwear (black_kneehighs 审计样本)
    ("_kneehighs",          "clothing", "legwear"),           # EXT
    # EXT: _legwear→legwear (argyle/asymmetrical/black/blue/brown/fishnet/grey/lace-trimmed_legwear 审计样本)
    ("_legwear",            "clothing", "legwear"),           # EXT

    # ── clothing: footwear ──
    ("_boots",              "clothing", "footwear"),
    ("_shoes",              "clothing", "footwear"),
    ("_heels",              "clothing", "footwear"),
    ("_sandals",            "clothing", "footwear"),
    # EXT: _footwear→footwear (black/blue/brown/green/grey/pink/platform/purple/red/cross-laced_footwear 审计样本)
    ("_footwear",           "clothing", "footwear"),          # EXT

    # ── clothing: headwear ──
    ("_hat",                "clothing", "headwear"),
    ("_cap",                "clothing", "headwear"),
    ("_crown",              "clothing", "headwear"),
    ("_helmet",             "clothing", "headwear"),
    # EXT: _headwear→headwear (black/blue/brown_headwear, adjusting_headwear 审计样本)
    ("_headwear",           "clothing", "headwear"),          # EXT
    # EXT: _hairband→headwear (black/blue/red/white_hairband 审计样本, 头部佩戴物)
    ("_hairband",           "clothing", "headwear"),          # EXT
    # EXT: _hair_ornament→headwear (anchor/butterfly/crescent/feather/food-themed/frog/star_hair_ornament 审计样本, bunny_hair_ornament 原错分 body/hair_style 现已修正)
    ("_hair_ornament",      "clothing", "headwear"),          # EXT
    # EXT: _hat_ornament→headwear (crescent/star_hat_ornament 审计样本)
    ("_hat_ornament",       "clothing", "headwear"),          # EXT
    # EXT: _veil→headwear (bridal_veil 审计样本)
    ("_veil",               "clothing", "headwear"),          # EXT

    # ── clothing: underwear ──
    ("_panties",            "clothing", "underwear"),
    ("_bra",                "clothing", "underwear"),
    ("_lingerie",           "clothing", "underwear"),

    # ── clothing: handwear ──
    ("_gloves",             "clothing", "handwear"),

    # ── clothing: sleeves ──
    ("_sleeves",            "clothing", "sleeves"),
    ("_sleeveless",         "clothing", "sleeves"),

    # ── clothing: armor ──
    ("_armor",              "clothing", "armor"),
    ("_gauntlets",          "clothing", "armor"),
    ("_greaves",            "clothing", "armor"),
    ("_breastplate",        "clothing", "armor"),

    # ── clothing: uniform ──
    ("_uniform",            "clothing", "uniform"),
    # EXT: _serafuku→uniform (black_serafuku 审计样本, 水手服=学校制服)
    ("_serafuku",           "clothing", "uniform"),           # EXT

    # ── clothing: swimwear ──
    ("_swimsuit",           "clothing", "swimwear"),
    ("_bikini",             "clothing", "swimwear"),

    # ── clothing: skin_exposure ──
    ("_cutout",             "clothing", "skin_exposure"),
    ("_bare_shoulders",     "clothing", "skin_exposure"),
    ("_bare_back",          "clothing", "skin_exposure"),
    ("_bare_legs",          "clothing", "skin_exposure"),
    ("_bare_midriff",       "clothing", "skin_exposure"),

    # ── clothing: clothing_state ──
    ("_open_clothes",       "clothing", "clothing_state"),
    ("_torn_clothes",       "clothing", "clothing_state"),
    ("_lift",               "clothing", "clothing_state"),
    ("_pulled_down",        "clothing", "clothing_state"),

    # ── clothing: accessory ──
    # EXT: _collar→accessory (animal_collar, black/white/sailor_collar 审计样本; 注意 standalone "collar" 被 C-class 覆盖为 garment_detail)
    ("_collar",             "clothing", "accessory"),         # EXT
    # EXT: _choker→accessory (black_choker 审计样本, 配饰)
    ("_choker",             "clothing", "accessory"),         # EXT
    # EXT: _necktie→accessory (aqua_necktie 审计样本)
    ("_necktie",            "clothing", "accessory"),         # EXT
    # EXT: _neckerchief→accessory (black_neckerchief 审计样本)
    ("_neckerchief",        "clothing", "accessory"),         # EXT
    # EXT: _bowtie→accessory (black_bowtie 审计样本)
    ("_bowtie",             "clothing", "accessory"),         # EXT
    # EXT: _belt→accessory (black_belt 审计样本; 注意 belt_buckle→garment_detail via C-class)
    ("_belt",               "clothing", "accessory"),         # EXT
    # EXT: _scarf→accessory (black/blue/head/plaid_scarf 审计样本, 原错分 body/skin)
    ("_scarf",              "clothing", "accessory"),         # EXT
    # EXT: _earrings→accessory (审计样本, 耳饰)
    ("_earrings",           "clothing", "accessory"),         # EXT
    # EXT: _necklace→accessory (bead_necklace 审计样本)
    ("_necklace",           "clothing", "accessory"),         # EXT
    # EXT: _bracelet→accessory (bead/spiked_bracelet 审计样本)
    ("_bracelet",           "clothing", "accessory"),         # EXT
    # EXT: _ribbon→accessory (arm_ribbon 审计样本; 注意 standalone "ribbon" 被 C-class 覆盖为 garment_detail, hair_ribbon 被 C-class 覆盖为 headwear)
    ("_ribbon",             "clothing", "accessory"),         # EXT

    # ── pose ──
    ("_standing",           "pose",     "body_pose"),
    ("_sitting",            "pose",     "body_pose"),
    ("_kneeling",           "pose",     "body_pose"),
    ("_lying",              "pose",     "body_pose"),
    # EXT: _stance→body_pose (fighting_stance 审计样本, 原错分 body/skin)
    ("_stance",             "pose",     "body_pose"),         # EXT
    # EXT: _position→body_pose (cowgirl_position 审计样本; sexual positions 被 C-class 覆盖)
    ("_position",           "pose",     "body_pose"),         # EXT
    ("_looking_at",         "pose",     "gaze"),
    ("_looking_away",       "pose",     "gaze"),
    ("_looking_back",       "pose",     "gaze"),
    ("_looking_up",         "pose",     "gaze"),
    ("_looking_down",       "pose",     "gaze"),
    # EXT: _masturbation→sexual_act (female_masturbation 审计样本, 无歧义)
    ("_masturbation",       "pose",     "sexual_act"),        # EXT
    # EXT: _orgasm→sexual_act (female_orgasm 审计样本)
    ("_orgasm",             "pose",     "sexual_act"),        # EXT
    # EXT: _ejaculation→sexual_act (female_ejaculation 审计样本)
    ("_ejaculation",        "pose",     "sexual_act"),        # EXT
    # EXT: _penetration→sexual_act (double/anal_object/vaginal_object_penetration 审计样本)
    ("_penetration",        "pose",     "sexual_act"),        # EXT
    # EXT: _threesome→sexual_act (ffm_threesome 审计样本)
    ("_threesome",          "pose",     "sexual_act"),        # EXT

    # ── expression ──
    ("_smile",              "expression", "emotion"),
    ("_angry",              "expression", "emotion"),
    ("_crying",             "expression", "emotion"),
    ("_sad",                "expression", "emotion"),
    ("_surprised",          "expression", "emotion"),
    ("_embarrassed",        "expression", "emotion"),
    ("_nervous",            "expression", "emotion"),
    ("_scared",             "expression", "emotion"),
    ("_blush",              "expression", "emotion"),
    ("_mouth",              "expression", "mouth"),
    ("_lips",               "expression", "mouth"),
    ("_tongue",             "expression", "mouth"),

    # ── lighting (category only) ──
    ("_light",              "lighting", ""),
    ("_lighting",           "lighting", ""),
    ("_glow",               "lighting", ""),
    ("_shadow",             "lighting", ""),

    # ── scene ──
    ("_background",         "scene",    "background"),

    # ── composition (category only) ──
    ("_view",               "composition", ""),
    ("_shot",               "composition", ""),
    ("_angle",              "composition", ""),

    # ═══════════════════════════════════════════════════════════════
    # Phase 2 extensions (audit/sdxl-consolidation-step1, 2026-05-31)
    # Target: 2,405 longtail+other entries (parquet cat 0 = general)
    # ═══════════════════════════════════════════════════════════════

    # ── clothing: costume ──
    # _costume suffix is unambiguous (dog_costume, cow_costume, dinosaur_costume)
    ("_costume",            "clothing", "costume"),

    # ── clothing: garment_detail / pattern ──
    # _print suffix = pattern on fabric (dog_print, fox_print, ghost_print, giraffe_print)
    ("_print",              "clothing", "pattern"),
    # _strap suffix = garment strap element (knee_strap, leather_strap, shin_strap)
    ("_strap",              "clothing", "garment_detail"),
    # _trim suffix = decorative trim on clothing (lace_trim, fur_trim)
    ("_trim",               "clothing", "garment_detail"),
    # _hood suffix = hood element on garment (dog_hood, frog_hood, tiger_hood — animal hoods are headwear accessories)
    ("_hood",               "clothing", "headwear"),

    # ── clothing: underwear (generic) ──
    # _underwear suffix = underwear item (green_male_underwear, smelling_underwear)
    # NOTE: _panties/_bra/_lingerie are already covered; this catches male underwear etc.
    ("_underwear",          "clothing", "underwear"),
    # _buruma suffix = bloomers/gym shorts (Japanese school gym wear)
    ("_buruma",             "clothing", "lower_body"),
    # _hakama suffix = traditional Japanese hakama pants
    ("_hakama",             "clothing", "lower_body"),
    # _pajamas suffix = sleepwear
    ("_pajamas",            "clothing", "dress"),
    # _leotard suffix = leotard/bodysuit
    ("_leotard",            "clothing", "dress"),
    # _yukata suffix = casual kimono
    ("_yukata",             "clothing", "dress"),
    # _apron suffix = apron
    ("_apron",              "clothing", "upper_body"),

    # ── clothing: clothing_state (removal) ──
    # _removed suffix = clothing removed state (dress_removed, kimono_removed, pantyhose_removed)
    ("_removed",            "clothing", "clothing_state"),

    # ── clothing: headwear / accessory extensions ──
    # _mask suffix = face mask (oxygen_mask, tengu_mask, welding_mask, wrestling_mask)
    ("_mask",               "clothing", "headwear"),
    # _eyewear suffix = eyewear (orange-framed_eyewear, triangular_eyewear)
    ("_eyewear",            "clothing", "accessory"),
    # _glasses suffix = glasses (funny_glasses, shooting_glasses, x-ray_glasses)
    ("_glasses",            "clothing", "accessory"),
    # _headband suffix = headband
    ("_headband",           "clothing", "headwear"),
    # _hairpin suffix = hairpin
    ("_hairpin",            "clothing", "headwear"),

    # ── pose: body_pose / action ──
    # _pose suffix = body pose (dojikko_pose, symmetrical_hand_pose)
    ("_pose",               "pose",     "body_pose"),
    # _dance suffix = dance action
    ("_dance",              "pose",     "action"),
    # _fight suffix = fight action
    ("_fight",              "pose",     "action"),
    # _biting suffix = biting action
    ("_biting",             "pose",     "action"),
    # _sucking suffix = sucking action
    ("_sucking",            "pose",     "action"),
    # _hug suffix = hugging interaction
    ("_hug",                "pose",     "interaction"),
    # _grab suffix = grabbing action
    ("_grab",               "pose",     "action"),
    # _pull suffix = pulling action
    ("_pull",               "pose",     "action"),
    # _tug suffix = tugging action
    ("_tug",                "pose",     "action"),

    # ── object: weapon ──
    # _sword suffix = sword weapon
    ("_sword",              "object",   "weapon"),
    # _gun suffix = gun weapon (stun_gun, syringe_gun — stun gun is a weapon)
    ("_gun",                "object",   "weapon"),
    # _blade suffix = blade weapon
    ("_blade",              "object",   "weapon"),
    # _cannon suffix = cannon weapon
    ("_cannon",             "object",   "weapon"),
    # _rifle suffix = rifle weapon
    ("_rifle",              "object",   "weapon"),
    # _shield suffix = shield (subcategory of armor/weapon)
    ("_shield",             "object",   "weapon"),

    # ── object: prop ──
    # _flag suffix = flag object
    ("_flag",               "object",   "prop"),
    # _ball suffix = ball object (sports/game balls)
    ("_ball",               "object",   "prop"),
    # _bag suffix = bag object
    ("_bag",                "object",   "prop"),
    # _bottle suffix = bottle object
    ("_bottle",             "object",   "prop"),
    # _umbrella suffix = umbrella
    ("_umbrella",           "object",   "prop"),
    # _bell suffix = bell object
    ("_bell",               "object",   "prop"),
    # _lantern suffix = lantern
    ("_lantern",            "object",   "prop"),
    # _poster suffix = poster
    ("_poster",             "object",   "prop"),
    # _scroll suffix = scroll
    ("_scroll",             "object",   "prop"),
    # _statue suffix = statue
    ("_statue",             "object",   "prop"),
    # _trophy suffix = trophy
    ("_trophy",             "object",   "prop"),
    # _pillow suffix = pillow
    ("_pillow",             "object",   "prop"),
    # _toy suffix = toy
    ("_toy",                "object",   "prop"),
    # _doll suffix = doll
    ("_doll",               "object",   "prop"),
    # _net suffix = net object
    ("_net",                "object",   "prop"),

    # ── object: food ──
    # _fruit suffix = fruit food
    ("_fruit",              "object",   "food"),
    # _drink suffix = drink
    ("_drink",              "object",   "food"),
    # _cake suffix = cake
    ("_cake",               "object",   "food"),
    # _bread suffix = bread
    ("_bread",              "object",   "food"),
    # _cookie suffix = cookie
    ("_cookie",             "object",   "food"),
    # _candy suffix = candy
    ("_candy",              "object",   "food"),
    # _milk suffix = milk drink
    ("_milk",               "object",   "food"),

    # ── object: vehicle ──
    # _vehicle suffix = vehicle
    ("_vehicle",            "object",   "vehicle"),
    # _tank suffix = tank vehicle (NOT water tank — overridden by _fish_tank, _think_tank etc. via C-class if needed)
    # NOTE: be conservative — _tank could also be tank_top. But _tank_top is longer (9 chars vs 5 chars) and matches first.
    ("_tank",               "object",   "vehicle"),

    # ── object: instrument ──
    # _instrument suffix = musical instrument
    ("_instrument",         "object",   "instrument"),

    # ── object: nature_element ──
    # _flower suffix = flower (shoe_flower, smelling_flower, tail_flower, wrist_flower — most are flower decorations)
    ("_flower",             "object",   "nature_element"),
    # _tree suffix = tree
    ("_tree",               "object",   "nature_element"),
    # _leaf suffix = leaf
    ("_leaf",               "object",   "nature_element"),
    # _seed suffix = seed
    ("_seed",               "object",   "nature_element"),

    # ── object: animal ──
    # _dog suffix = dog
    ("_dog",                "object",   "animal"),
    # _shark suffix = shark
    ("_shark",              "object",   "animal"),

    # ── scene: location ──
    # _mountain suffix = mountain location
    ("_mountain",           "scene",    "location"),
    # _river suffix = river
    ("_river",              "scene",    "location"),
    # _lake suffix = lake
    ("_lake",               "scene",    "location"),
    # _island suffix = island
    ("_island",             "scene",    "location"),
    # _tower suffix = tower structure (tokyo_tower, transmission_tower)
    ("_tower",              "scene",    "location"),
    # _temple suffix = temple
    ("_temple",             "scene",    "location"),
    # _shrine suffix = shrine
    ("_shrine",             "scene",    "location"),
    # _castle suffix = castle
    ("_castle",             "scene",    "location"),
    # _palace suffix = palace
    ("_palace",             "scene",    "location"),
    # _bridge suffix = bridge
    ("_bridge",             "scene",    "location"),

    # ── scene: setting_detail ──
    # _street suffix = street
    ("_street",             "scene",    "setting_detail"),
    # _fence suffix = fence
    ("_fence",              "scene",    "setting_detail"),
    # _gate suffix = gate
    ("_gate",               "scene",    "setting_detail"),
    # _stair suffix = stairs
    ("_stair",              "scene",    "setting_detail"),
    # _pillar suffix = pillar
    ("_pillar",             "scene",    "setting_detail"),

    # ── scene: event ──
    # _festival suffix = festival event
    ("_festival",           "scene",    "event"),
    # _ceremony suffix = ceremony
    ("_ceremony",           "scene",    "event"),
    # _parade suffix = parade
    ("_parade",             "scene",    "event"),
    # _competition suffix = competition
    ("_competition",        "scene",    "event"),
    # _tournament suffix = tournament
    ("_tournament",         "scene",    "event"),
    # _performance suffix = performance
    ("_performance",        "scene",    "event"),
    # _concert suffix = concert
    ("_concert",            "scene",    "event"),

    # ── character: subject_count ──
    # _girl suffix = girl character count
    ("_girl",               "character", "subject_count"),
    # _boy suffix = boy character count
    ("_boy",                "character", "subject_count"),
    # _girls suffix = girls (plural)
    ("_girls",              "character", "subject_count"),
    # _boys suffix = boys (plural)
    ("_boys",               "character", "subject_count"),
    # _child suffix = child
    ("_child",              "character", "age_group"),

    # ── character: species ──
    # _angel suffix = angel species
    ("_angel",              "character", "species"),
    # _demon suffix = demon species
    ("_demon",              "character", "species"),
    # _fairy suffix = fairy species
    ("_fairy",              "character", "species"),
    # _dragon suffix = dragon species
    ("_dragon",             "character", "species"),

    # ── character: role ──
    # _ninja suffix = ninja role
    ("_ninja",              "character", "role"),
    # _samurai suffix = samurai role
    ("_samurai",            "character", "role"),
    # _maid suffix = maid role
    ("_maid",               "character", "role"),

    # ── style: theme / art_medium ──
    # _magic suffix = magic theme
    ("_magic",              "style",    "theme"),
    # _art suffix = art medium (NOT part of "heart" etc. — longer suffixes match first)
    ("_art",                "style",    "art_medium"),
    # _sketch suffix = sketch style
    ("_sketch",             "style",    "art_medium"),
    # _watercolor suffix = watercolor medium
    ("_watercolor",         "style",    "art_medium"),
    # _lineart suffix = lineart rendering
    ("_lineart",            "style",    "rendering"),
    # _chibi suffix = chibi style
    ("_chibi",              "style",    "art_style"),
    # _style suffix = art style
    ("_style",              "style",    "art_style"),
    # _theme suffix = theme
    ("_theme",              "style",    "theme"),
    # _challenge suffix = art challenge/event
    ("_challenge",          "style",    "theme"),

    # ── composition: text/symbol ──
    # _symbol suffix = on-image symbol
    ("_symbol",             "composition", "text"),
    # _sign suffix = on-image sign
    ("_sign",               "composition", "text"),
    # _writing suffix = on-image writing
    ("_writing",            "composition", "text"),
    # _card suffix = card (playing card, card game card)
    ("_card",               "composition", "text"),
    # _outline suffix = outline rendering/shape
    ("_outline",            "composition", "framing"),
    # _censor suffix = censor
    ("_censor",             "composition", "censor"),

    # ── lighting: light_effect ──
    # _glow is already covered above; these are additional
    # _flash suffix = flash lighting
    ("_flash",              "lighting", "light_effect"),

    # ── body: body_features (additional) ──
    # _paws suffix = paw body feature (animal)
    ("_paws",               "body",     "body_features"),
    # _sclera suffix = sclera eye feature
    ("_sclera",             "body",     "eye_features"),
    # _teeth suffix = teeth
    ("_teeth",              "body",     "face"),
    # _nose suffix = nose
    ("_nose",               "body",     "face"),
    # _eye suffix = eye (NOTE: short suffix — longer patterns _looking_at_... match first via A_CLASS ordering)
    ("_eye",                "body",     "eye_features"),

    # ── clothing: suit (formal/wetsuit/etc, shorter than _swimsuit/_bodysuit which match first) ──
    # NOTE: _swimsuit (9 chars), _bodysuit (9 chars), _wetsuit (8 chars) all match before _suit (5 chars)
    # The remaining _suit entries are things like gantz_suit, fortified_suit, gimp_suit
    ("_suit",               "clothing", "suit"),

    # ── clothing: _sleeves is already covered (line 158); _sleeveless is covered (line 159)
    # _sleeve singular — catch edge cases
    ("_sleeve",             "clothing", "sleeves"),

    # ── clothing: other garment types ──
    # _duster suffix = duster coat
    ("_duster",             "clothing", "outerwear"),
    # _capelet suffix = small cape
    ("_capelet",            "clothing", "outerwear"),
    # _innertube suffix = innertube (pool float)
    ("_innertube",          "object",   "prop"),

    # ── body: body_fluids ──
    # _milk can be body_fluids in certain contexts (breast_milk, etc.) — but _milk is already mapped to object/food above.
    # Override with a SHORTER suffix won't happen (longer matches first).
    # _nipples suffix = body part
    ("_nipples",            "body",     "breasts"),

    # ── additional pose actions ──
    # _drive suffix = driving action
    ("_drive",              "pose",     "action"),
    # _slip suffix = slipping action
    ("_slip",               "pose",     "action"),
]

# Sort by suffix length descending (longest match wins)
A_CLASS = sorted(A_CLASS_RAW, key=lambda x: -len(x[0]))

# Suffixes in the core documented set (reclassify_rules.md)
_STRICT_SUFFIXES = {
    "_hair", "_eyes", "_ears", "_tail", "_wings", "_horns", "_skin",
    "_breasts", "_boobs",
    "_dress", "_skirt", "_shirt", "_blouse", "_pants", "_jeans", "_shorts",
    "_coat", "_jacket", "_socks", "_stockings", "_thighhighs",
    "_boots", "_shoes", "_heels", "_sandals",
    "_hat", "_cap", "_crown", "_helmet",
    "_panties", "_bra", "_lingerie",
    "_gloves", "_sleeves", "_sleeveless",
    "_armor", "_gauntlets", "_greaves", "_breastplate",
    "_uniform", "_swimsuit", "_bikini",
    "_cutout", "_bare_shoulders", "_bare_back", "_bare_legs", "_bare_midriff",
    "_open_clothes", "_torn_clothes", "_lift", "_pulled_down",
    "_standing", "_sitting", "_kneeling", "_lying",
    "_looking_at", "_looking_away", "_looking_back", "_looking_up", "_looking_down",
    "_smile", "_angry", "_crying", "_sad", "_surprised", "_embarrassed",
    "_nervous", "_scared", "_blush",
    "_mouth", "_lips", "_tongue",
    "_light", "_lighting", "_glow", "_shadow",
    "_background",
    "_view", "_shot", "_angle",
}


# ============================================================================
# B-class: Prefix Matching Rules
# ============================================================================
B_CLASS = [
    ("from_",       "composition", "camera_angle"),
    ("against_",    "scene",       "setting_detail"),
]


# ============================================================================
# C-class: Exact Match Rules (White-list, Human-curated)
# ============================================================================
# These OVERRIDE A/B-class results (C runs AFTER A/B, per reclassify_rules.md).
# Built in layers: C1→C2→C2b→C3→C4→C4b→C5→C6→C7→C8→C9→C10→C11
# Later entries override earlier ones for the same `en` key.
# Entries marked # EXT include derivation source.

C_CLASS = {}

# ── C1: body ─────────────────────────────────────────────────────
C_CLASS.update({
    "chibi":                ("body",     "body_type"),
    "stomach":              ("body",     "body_features"),
    "feet":                 ("body",     "body_features"),
    "legs":                 ("body",     "body_features"),
    "groin":                ("body",     "body_features"),
    "toes":                 ("body",     "body_features"),
    "soles":                ("body",     "body_features"),
    "back":                 ("body",     "body_features"),
    "mole":                 ("body",     "skin"),
    "makeup":               ("body",     "skin"),
    "sweat":                ("body",     "body_fluids"),
    "tears":                ("body",     "body_fluids"),
    "cum":                  ("body",     "body_fluids"),
    "saliva":               ("body",     "body_fluids"),
    "blood":                ("body",     "body_fluids"),
    "wet":                  ("body",     "body_fluids"),
    # ── EXT: 审计 core+common 单字身体词, 无歧义 ──
    "abs":                  ("body",     "body_features"),       # EXT: core 审计
    "ankle":                ("body",     "body_features"),       # EXT: 审计
    "arm":                  ("body",     "body_features"),       # EXT: 审计
    "armpits":              ("body",     "body_features"),       # EXT: core 审计
    "ass":                  ("body",     "body_features"),       # EXT: 审计
    "belly":                ("body",     "body_features"),       # EXT: 审计
    "butt":                 ("body",     "body_features"),       # EXT: 审计
    "butt_crack":           ("body",     "body_features"),       # EXT: 审计
    "navel":                ("body",     "body_features"),       # EXT: 审计
    "collarbone":           ("body",     "body_features"),       # EXT: 审计
    "thighs":               ("body",     "body_features"),       # EXT: 审计
    "nipple":               ("body",     "breasts"),             # EXT: 审计
    "nipples":              ("body",     "breasts"),             # EXT: 审计
    "areola":               ("body",     "breasts"),             # EXT: 审计
    "areolae":              ("body",     "breasts"),             # EXT: 审计
    "breast":               ("body",     "breasts"),             # EXT: 审计
    "flat_chest":           ("body",     "breasts"),             # EXT: 审计
    "breasts_apart":        ("body",     "breasts"),             # EXT: 审计
    "breasts_out":          ("body",     "breasts"),             # EXT: 审计
    "covered_nipples":      ("body",     "breasts"),             # EXT: 审计
    "inverted_nipples":     ("body",     "breasts"),             # EXT: 审计
    "large_areolae":        ("body",     "breasts"),             # EXT: 审计
    "pussy":                ("body",     "genitalia"),           # EXT: 审计
    "penis":                ("body",     "genitalia"),           # EXT: 审计
    "vagina":               ("body",     "genitalia"),           # EXT: 审计
    "clitoris":             ("body",     "genitalia"),           # EXT: 审计
    "anus":                 ("body",     "genitalia"),           # EXT: 审计
    "testicles":            ("body",     "genitalia"),           # EXT: 审计
    "cameltoe":             ("body",     "genitalia"),           # EXT: 审计
    "foreskin":             ("body",     "genitalia"),           # EXT: 审计
    "veiny_penis":          ("body",     "genitalia"),           # EXT: 审计
    "huge_penis":           ("body",     "genitalia"),           # EXT: 审计
    "large_penis":          ("body",     "genitalia"),           # EXT: 审计
    "multiple_penises":     ("body",     "genitalia"),           # EXT: 审计
    "partially_visible_vulva": ("body",  "genitalia"),           # EXT: 审计
    "spread_pussy":         ("body",     "genitalia"),           # EXT: 审计
    "pupil":                ("body",     "eye_features"),        # EXT: 审计
    "eyelashes":            ("body",     "eye_features"),        # EXT: 审计
    "eyelash":              ("body",     "eye_features"),        # EXT: 审计
    "eyebrows":             ("body",     "eye_features"),        # EXT: 审计
    "eyebrow":              ("body",     "eye_features"),        # EXT: 审计
    "heterochromia":        ("body",     "eye_color"),           # EXT: 审计
    "ahoge":                ("body",     "hair_style"),          # EXT: core 审计
    "bangs":                ("body",     "hair_style"),          # EXT: core 审计
    "braid":                ("body",     "hair_style"),          # EXT: 审计
    "bald":                 ("body",     "hair_style"),          # EXT: 审计
    "blunt_bangs":          ("body",     "hair_style"),          # EXT: 审计
    "bob_cut":              ("body",     "hair_style"),          # EXT: 审计
    "short_hair_with_long_locks": ("body", "hair_length"),       # EXT: 审计
    "muscular":             ("body",     "body_type"),           # EXT: 审计
    "muscular_female":      ("body",     "body_type"),           # EXT: 审计
    "muscular_male":        ("body",     "body_type"),           # EXT: 审计
    "broad_shoulders":      ("body",     "body_type"),           # EXT: 审计
    "pussy_juice":          ("body",     "body_fluids"),         # EXT: 审计
    "drooling":             ("body",     "body_fluids"),         # EXT: 审计
    "flying_sweatdrops":    ("body",     "body_fluids"),         # EXT: 审计
    "cum_string":           ("body",     "body_fluids"),         # EXT: 审计
    "blood_splatter":       ("body",     "body_fluids"),         # EXT: 审计
    "cum_in_pussy":         ("body",     "body_fluids"),         # EXT: 审计 (zh_gloss 机翻污染, 不处理)
    "cum_in_ass":           ("body",     "body_fluids"),         # EXT: 审计
    "cum_on_ass":           ("body",     "body_fluids"),         # EXT: 审计
    "cum_on_body":          ("body",     "body_fluids"),         # EXT: 审计
    "cum_on_clothes":       ("body",     "body_fluids"),         # EXT: 审计
    "blood_on_clothes":     ("body",     "body_fluids"),         # EXT: 审计
    "blood_on_face":        ("body",     "body_fluids"),         # EXT: 审计
    "arm_tattoo":           ("body",     "skin"),                # EXT: 审计
    "facial_tattoo":        ("body",     "skin"),                # EXT: 审计
    "mole_on_breast":       ("body",     "skin"),                # EXT: 审计
    "dark-skinned_female":  ("body",     "skin"),                # EXT: 审计
    "dark-skinned_male":    ("body",     "skin"),                # EXT: 审计
    "one-piece_tan":        ("body",     "skin"),                # EXT: 审计
    "scar_on_face":         ("body",     "skin"),                # EXT: 审计
    "scar_across_eye":      ("body",     "skin"),                # EXT: 审计
})

# ── C2: clothing ──────────────────────────────────────────────────
C_CLASS.update({
    "jewelry":              ("clothing", "accessory"),
    "glasses":              ("clothing", "accessory"),
    "sash":                 ("clothing", "accessory"),
    "ascot":                ("clothing", "accessory"),
    "obi":                  ("clothing", "accessory"),
    "apron":                ("clothing", "accessory"),
    "uniform":              ("clothing", "uniform"),
    "armor":                ("clothing", "armor"),
    "leotard":              ("clothing", "fetish_wear"),
    "mask":                 ("clothing", "headwear"),
    "capelet":              ("clothing", "outerwear"),
    "highleg":              ("clothing", "swimwear"),
    "topless":              ("clothing", "clothing_state"),
    "wet_clothes":          ("clothing", "clothing_state"),
    # ── EXT: 审计 core+common 单字服饰词, 无歧义 ──
    "belt":                 ("clothing", "accessory"),          # EXT: 审计
    "bandages":             ("clothing", "accessory"),          # EXT: 审计
    "beret":                ("clothing", "headwear"),           # EXT: 审计
    "crown":                ("clothing", "headwear"),           # EXT: 审计
    "eyepatch":             ("clothing", "headwear"),           # EXT: 审计
    "blazer":               ("clothing", "outerwear"),          # EXT: 审计
    "cardigan":             ("clothing", "outerwear"),          # EXT: 审计
    "cloak":                ("clothing", "outerwear"),          # EXT: 审计
    "cape":                 ("clothing", "outerwear"),          # EXT: 审计
    "coat":                 ("clothing", "outerwear"),          # EXT: 审计
    "boots":                ("clothing", "footwear"),           # EXT: 审计
    "loafers":              ("clothing", "footwear"),           # EXT: 审计
    "mary_janes":           ("clothing", "footwear"),           # EXT: 审计
    "barefoot":             ("clothing", "footwear"),           # EXT: 审计
    "blouse":               ("clothing", "upper_body"),         # EXT: 审计
    "tank_top":             ("clothing", "upper_body"),         # EXT: 审计
    "jeans":                ("clothing", "lower_body"),         # EXT: 审计
    "pants":                ("clothing", "lower_body"),         # EXT: 审计
    "shorts":               ("clothing", "lower_body"),         # EXT: 审计
    "skirt":                ("clothing", "lower_body"),         # EXT: 审计
    "miniskirt":            ("clothing", "lower_body"),         # EXT: 审计
    "bloomers":             ("clothing", "lower_body"),         # EXT: 审计
    "dress":                ("clothing", "dress"),              # EXT: 审计
    "kimono":               ("clothing", "dress"),              # EXT: 审计
    "nightgown":            ("clothing", "dress"),              # EXT: 审计
    "evening_gown":         ("clothing", "dress"),              # EXT: 审计
    "chinese_clothes":      ("clothing", "dress"),              # EXT: 审计
    "japanese_clothes":     ("clothing", "dress"),              # EXT: 审计
    "bodystocking":         ("clothing", "fetish_wear"),        # EXT: 审计
    "bodysuit":             ("clothing", "fetish_wear"),        # EXT: 审计
    "blindfold":            ("clothing", "fetish_wear"),        # EXT: 审计
    "handcuffs":            ("clothing", "fetish_wear"),        # EXT: 审计
    "wrist_cuffs":          ("clothing", "fetish_wear"),        # EXT: 审计
    "shackles":             ("clothing", "fetish_wear"),        # EXT: 审计
    "ball_gag":             ("clothing", "fetish_wear"),        # EXT: 审计
    "latex":                ("clothing", "fetish_wear"),        # EXT: 审计
    "leather":              ("clothing", "fetish_wear"),        # EXT: 审计
    "bra":                  ("clothing", "underwear"),          # EXT: 审计
    "panties":              ("clothing", "underwear"),          # EXT: 审计
    "lingerie":             ("clothing", "underwear"),          # EXT: 审计
    "camisole":             ("clothing", "underwear"),          # EXT: 审计
    "fundoshi":             ("clothing", "underwear"),          # EXT: 审计
    "loincloth":            ("clothing", "underwear"),          # EXT: 审计
    "thong":                ("clothing", "underwear"),          # EXT: 审计
    "underwear":            ("clothing", "underwear"),          # EXT: 审计
    "male_underwear":       ("clothing", "underwear"),          # EXT: 审计
    "swimsuit":             ("clothing", "swimwear"),           # EXT: 审计
    "bikini":               ("clothing", "swimwear"),           # EXT: 审计
    "gloves":               ("clothing", "handwear"),           # EXT: 审计
    "sleeveless":           ("clothing", "sleeves"),            # EXT: 审计
    "breastplate":          ("clothing", "armor"),              # EXT: 审计
    "gauntlets":            ("clothing", "armor"),              # EXT: 审计
    "greaves":              ("clothing", "armor"),              # EXT: 审计
    "bare_shoulders":       ("clothing", "skin_exposure"),      # EXT: 审计
    "bare_arms":            ("clothing", "skin_exposure"),      # EXT: 审计
    "bare_back":            ("clothing", "skin_exposure"),      # EXT: 审计
    "bare_legs":            ("clothing", "skin_exposure"),      # EXT: 审计
    "backless_outfit":      ("clothing", "skin_exposure"),      # EXT: 审计
    "strapless":            ("clothing", "skin_exposure"),      # EXT: 审计
    "sheer":                ("clothing", "skin_exposure"),      # EXT: 审计
    "transparent":          ("clothing", "skin_exposure"),      # EXT: 审计
    "nude":                 ("clothing", "clothing_state"),     # EXT: 审计
    "naked":                ("clothing", "clothing_state"),     # EXT: 审计
    "bottomless":           ("clothing", "clothing_state"),     # EXT: 审计
    "topless_male":         ("clothing", "clothing_state"),     # EXT: 审计
    "clothed":              ("clothing", "clothing_state"),     # EXT: 审计
    "open_clothes":         ("clothing", "clothing_state"),     # EXT: 审计
    "torn_clothes":         ("clothing", "clothing_state"),     # EXT: 审计
    "unzipped":             ("clothing", "clothing_state"),     # EXT: 审计
    "see-through":          ("clothing", "clothing_state"),     # EXT: 审计
    "cheerleader":          ("clothing", "costume"),            # EXT: 审计
    "cosplay":              ("clothing", "costume"),            # EXT: 审计
    "santa_costume":        ("clothing", "costume"),            # EXT: 审计
    "halloween_costume":    ("clothing", "costume"),            # EXT: 审计
    "animal_costume":       ("clothing", "costume"),            # EXT: 审计
    "alternate_costume":    ("clothing", "costume"),            # EXT: 审计
    "adapted_costume":      ("clothing", "costume"),            # EXT: 审计
    # color-prefixed base words (standalone forms for completeness)
    "choker":               ("clothing", "accessory"),          # EXT: 审计
    "necktie":              ("clothing", "accessory"),          # EXT: 审计
    "bowtie":               ("clothing", "accessory"),          # EXT: 审计
    "neckerchief":          ("clothing", "accessory"),          # EXT: 审计
    "anklet":               ("clothing", "accessory"),          # EXT: 审计
    "armlet":               ("clothing", "accessory"),          # EXT: 审计
    "arm_ribbon":           ("clothing", "accessory"),          # EXT: 审计
    "hair_ribbon":          ("clothing", "headwear"),           # EXT: 审计 (头部佩戴物, 非配饰)
    "veil":                 ("clothing", "headwear"),           # EXT: 审计
    "bridal_veil":          ("clothing", "headwear"),           # EXT: 审计
    "hair_ornament":        ("clothing", "headwear"),           # EXT: 审计
    "headwear":             ("clothing", "headwear"),           # EXT: 审计
    "legwear":              ("clothing", "legwear"),            # EXT: 审计
    "kneehighs":            ("clothing", "legwear"),            # EXT: 审计
    "fishnets":             ("clothing", "legwear"),            # EXT: 审计
    "pantyhose":            ("clothing", "legwear"),            # EXT: 审计
    "garter_straps":        ("clothing", "legwear"),            # EXT: 审计
    "footwear":             ("clothing", "footwear"),           # EXT: 审计
    "platform_footwear":    ("clothing", "footwear"),           # EXT: 审计
    "cross-laced_footwear": ("clothing", "footwear"),           # EXT: 审计
    "ankle_lace-up":        ("clothing", "footwear"),           # EXT: 审计
    "hoodie":               ("clothing", "outerwear"),          # EXT: 审计
    "vest":                 ("clothing", "outerwear"),          # EXT: 审计
    "sweater":              ("clothing", "upper_body"),         # EXT: 审计
    "crop_top":             ("clothing", "upper_body"),         # EXT: 审计
    "denim":                ("clothing", "lower_body"),         # EXT: 审计
    "scarf":                ("clothing", "accessory"),          # EXT: 审计
    "head_scarf":           ("clothing", "headwear"),           # EXT: 审计
    "earrings":             ("clothing", "accessory"),          # EXT: 审计
    "necklace":             ("clothing", "accessory"),          # EXT: 审计
    "bracelet":             ("clothing", "accessory"),          # EXT: 审计
    "watch":                ("clothing", "accessory"),          # EXT: 审计
    "animal_collar":        ("clothing", "accessory"),          # EXT: 审计
    "sailor_collar":        ("clothing", "accessory"),          # EXT: 审计
    "belt_buckle":          ("clothing", "garment_detail"),     # EXT: 审计 (buckle 是服饰构件, belt 是配饰)
    "belt_pouch":           ("clothing", "accessory"),          # EXT: 审计
    "clothes_writing":      ("clothing", "garment_detail"),     # EXT: 审计
    "engrish_text":         ("clothing", "garment_detail"),     # EXT: 审计
    "frilled_shirt_collar": ("clothing", "garment_detail"),     # EXT: 审计
    "dress_bow":            ("clothing", "garment_detail"),     # EXT: 审计 (dress_bow 不可独立穿脱, 属构件)
    "center_frills":        ("clothing", "garment_detail"),     # EXT: 审计
})

# ── C2b: clothing/garment_detail ──────────────────────────────────
# 2026-05-26 新增小类: 附着在衣物上的装饰元素/构件/辅料/纹样工艺
# 边界: vs accessory(可独立穿脱) / vs sleeves(袖部归 sleeves)
C_CLASS.update({
    "collar":               ("clothing", "garment_detail"),
    "frilled":              ("clothing", "garment_detail"),
    "buttons":              ("clothing", "garment_detail"),
    "striped":              ("clothing", "garment_detail"),
    "plaid":                ("clothing", "garment_detail"),
    "lace":                 ("clothing", "garment_detail"),
    "zipper":               ("clothing", "garment_detail"),
    "pocket":               ("clothing", "garment_detail"),
    "buckle":               ("clothing", "garment_detail"),
    "bow":                  ("clothing", "garment_detail"),
    "embroidery":           ("clothing", "garment_detail"),
    "hood":                 ("clothing", "garment_detail"),
    "ribbon":               ("clothing", "garment_detail"),
    "ribbon_trim":          ("clothing", "garment_detail"),
    "polka_dot":            ("clothing", "garment_detail"),
    "checkered":            ("clothing", "garment_detail"),
    "gingham":              ("clothing", "garment_detail"),
    "frills":               ("clothing", "garment_detail"),
    "drawstring":           ("clothing", "garment_detail"),
    "waistband":            ("clothing", "garment_detail"),
    "cuff":                 ("clothing", "garment_detail"),
    "lapel":                ("clothing", "garment_detail"),
    "neckline":             ("clothing", "garment_detail"),
    "turtleneck":           ("clothing", "garment_detail"),
    "button":               ("clothing", "garment_detail"),
    "studs":                ("clothing", "garment_detail"),
    "sequin":               ("clothing", "garment_detail"),
    "stitching":            ("clothing", "garment_detail"),
    # ── EXT: 审计发现 garment_detail 未充分应用 ──
    "fur_trim":             ("clothing", "garment_detail"),     # EXT: 审计 (frilled/fur_trim/detached_collar 原错分 upper_body/accessory)
    "detached_collar":      ("clothing", "garment_detail"),     # EXT: 审计 (A-class _collar→accessory 会被此 C-class 覆盖)
    "colored_stripes":      ("clothing", "garment_detail"),     # EXT: 审计
    "diagonal_stripes":     ("clothing", "garment_detail"),     # EXT: 审计
    "vertical_stripes":     ("clothing", "garment_detail"),     # EXT: 审计
    "checkered_clothes":    ("clothing", "garment_detail"),     # EXT: 审计
    "cross-laced_clothes":  ("clothing", "garment_detail"),     # EXT: 审计
    "floral_print":         ("clothing", "garment_detail"),     # EXT: 审计
    "animal_print":         ("clothing", "garment_detail"),     # EXT: 审计
    "shiny_clothes":        ("clothing", "garment_detail"),     # EXT: 审计
})

# ── C3: quality ───────────────────────────────────────────────────
C_CLASS.update({
    "highres":              ("quality",  "quality_booster"),
    "lowres":               ("quality",  "quality_defect"),
    "blurry":               ("quality",  "quality_defect"),
    # EXT: 审计
    "absurdres":            ("quality",  "quality_booster"),    # EXT: core 审计
    "depth_of_field":       ("quality",  "technical"),          # EXT: 审计
    "motion_blur":          ("quality",  "technical"),          # EXT: 审计
    "film_grain":           ("quality",  "technical"),          # EXT: 审计
    "chromatic_aberration": ("quality",  "technical"),          # EXT: 审计
    "soft_focus":           ("quality",  "technical"),          # EXT: 审计
})

# ── C4: pose ──────────────────────────────────────────────────────
C_CLASS.update({
    "hug":                  ("pose",     "interaction"),
    "wariza":               ("pose",     "body_pose"),
    "sex":                  ("pose",     "sexual_act"),
    "vaginal":              ("pose",     "sexual_act"),
    "holding_hands":        ("pose",     "interaction"),
    "carrying":             ("pose",     "interaction"),
    # ── EXT: 审计 ──
    "all_fours":            ("pose",     "body_pose"),          # EXT: core 审计
    "bent_over":            ("pose",     "body_pose"),          # EXT: 审计
    "crossed_legs":         ("pose",     "body_pose"),          # EXT: 审计
    "contrapposto":         ("pose",     "body_pose"),          # EXT: 审计 (绘画术语, 塞得进)
    "dynamic_pose":         ("pose",     "body_pose"),          # EXT: 审计 (绘画术语, 塞得进)
    "leaning_back":         ("pose",     "body_pose"),          # EXT: 审计
    "leaning_forward":      ("pose",     "body_pose"),          # EXT: 审计
    "leaning_to_the_side":  ("pose",     "body_pose"),          # EXT: 审计
    "legs_up":              ("pose",     "body_pose"),          # EXT: 审计
    "on_back":              ("pose",     "body_pose"),          # EXT: 审计
    "on_bed":               ("pose",     "body_pose"),          # EXT: 审计 (was object prop — wrong)
    "head_tilt":            ("pose",     "body_pose"),          # EXT: 审计
    "knees_together_feet_apart": ("pose", "body_pose"),         # EXT: 审计
    "flying_kick":          ("pose",     "action"),             # EXT: 审计
    "hand_on_hip":          ("pose",     "gesture"),            # EXT: 审计
    "hand_on_own_hip":      ("pose",     "gesture"),            # EXT: 审计
    "hands_on_hips":        ("pose",     "gesture"),            # EXT: 审计 (D-class 已确保与 hand_on_hip 同为 gesture)
    "arms_behind_back":     ("pose",     "gesture"),            # EXT: 审计
    "arms_behind_head":     ("pose",     "gesture"),            # EXT: 审计
    "arms_up":              ("pose",     "gesture"),            # EXT: 审计
    "arm_up":               ("pose",     "gesture"),            # EXT: 审计
    "hands_up":             ("pose",     "gesture"),            # EXT: 审计
    "hand_up":              ("pose",     "gesture"),            # EXT: 审计
    "crossed_arms":         ("pose",     "gesture"),            # EXT: 审计
    "hand_in_pocket":       ("pose",     "gesture"),            # EXT: 审计
    "thumbs_up":            ("pose",     "gesture"),            # EXT: 审计
    "middle_finger":        ("pose",     "gesture"),            # EXT: 审计
    "index_finger_raised":  ("pose",     "gesture"),            # EXT: 审计
    "pointing_at_viewer":   ("pose",     "gesture"),            # EXT: 审计
    "heart_hands":          ("pose",     "gesture"),            # EXT: 审计
    "eye_contact":          ("pose",     "gaze"),               # EXT: 审计
    "looking_at_viewer":    ("pose",     "gaze"),               # EXT: 审计
    "looking_at_another":   ("pose",     "gaze"),               # EXT: 审计
    "looking_away":         ("pose",     "gaze"),               # EXT: 审计
    "looking_back":         ("pose",     "gaze"),               # EXT: 审计
    "looking_down":         ("pose",     "gaze"),               # EXT: 审计
    "looking_up":           ("pose",     "gaze"),               # EXT: 审计
    "looking_to_the_side":  ("pose",     "gaze"),               # EXT: 审计
    "holding":              ("pose",     "action"),             # EXT: 审计
    "grabbing":             ("pose",     "action"),             # EXT: 审计
    "grabbing_from_behind": ("pose",     "action"),             # EXT: 审计
    "flying":               ("pose",     "action"),             # EXT: 审计
    "floating":             ("pose",     "action"),             # EXT: 审计
    "dancing":              ("pose",     "action"),             # EXT: 审计
    "cooking":              ("pose",     "action"),             # EXT: 审计
    "drinking":             ("pose",     "action"),             # EXT: 审计
    "eating":               ("pose",     "action"),             # EXT: 审计
    "biting":               ("pose",     "action"),             # EXT: 审计
    "adjusting_clothes":    ("pose",     "action"),             # EXT: 审计
    "adjusting_eyewear":    ("pose",     "action"),             # EXT: 审计
    "adjusting_headwear":   ("pose",     "action"),             # EXT: 审计
    "holding_animal":       ("pose",     "action"),             # EXT: 审计
    "arm_support":          ("pose",     "action"),             # EXT: 审计
    "embrace":              ("pose",     "interaction"),        # EXT: 审计
    "back-to-back":         ("pose",     "interaction"),        # EXT: 审计
    "princess_carry":       ("pose",     "interaction"),        # EXT: 审计
    "interlocked_fingers":  ("pose",     "interaction"),        # EXT: 审计
    "fellatio":             ("pose",     "sexual_act"),         # EXT: 审计
    "cunnilingus":          ("pose",     "sexual_act"),         # EXT: 审计
    "double_penetration":   ("pose",     "sexual_act"),         # EXT: 审计
    "gangbang":             ("pose",     "sexual_act"),         # EXT: 审计
    "group_sex":            ("pose",     "sexual_act"),         # EXT: 审计
    "cowgirl_position":     ("pose",     "sexual_act"),         # EXT: 审计 (C-class 覆盖 A-class _position→body_pose)
    "clothed_sex":          ("pose",     "sexual_act"),         # EXT: 审计
    "ffm_threesome":        ("pose",     "sexual_act"),         # EXT: 审计
    "female_masturbation":  ("pose",     "sexual_act"),         # EXT: 审计
    "female_ejaculation":   ("pose",     "sexual_act"),         # EXT: 审计
    "female_orgasm":        ("pose",     "sexual_act"),         # EXT: 审计
    "ejaculation":          ("pose",     "sexual_act"),         # EXT: 审计
    "after_sex":            ("pose",     "sexual_act"),         # EXT: 审计
    "anal_object_insertion": ("pose",    "sexual_act"),         # EXT: 审计
    "vaginal_object_insertion": ("pose", "sexual_act"),         # EXT: 审计
    "anal_beads":           ("object",   "sex_toy"),            # EXT: 审计 (性玩具, 不是行为)
    "bound_arms":           ("pose",     "restraint"),          # EXT: 审计
    "bound_wrists":         ("pose",     "restraint"),          # EXT: 审计
    "restrained":           ("pose",     "restraint"),          # EXT: 审计
})

# ── C4b: body/face (2026-05-26 新增) ─────────────────────────────
# OVERRIDES earlier C1 entries for mole, makeup
C_CLASS.update({
    "makeup":               ("body",     "face"),
    "lipstick":             ("body",     "face"),
    "eyeshadow":            ("body",     "face"),
    "facepaint":            ("body",     "face"),
    "mole":                 ("body",     "face"),
    "fang":                 ("body",     "face"),
    "fangs":                ("body",     "face"),
    "freckles":             ("body",     "face"),
    "facial_hair":          ("body",     "face"),
    "blush_mark":           ("body",     "face"),
    "eyeliner":             ("body",     "face"),
    "mascara":              ("body",     "face"),
    "cosmetics":            ("body",     "face"),
    "whisker_markings":     ("body",     "face"),
    # EXT: 审计
    "colored_eyelashes":    ("body",     "face"),              # EXT: 审计
    "lip_gloss":            ("body",     "face"),              # EXT: 审计
})

# ── C5: expression ────────────────────────────────────────────────
C_CLASS.update({
    "frown":                ("expression", "emotion"),
    # EXT: 审计
    "angry":                ("expression", "emotion"),         # EXT: 审计
    "anger_vein":           ("expression", "emotion"),         # EXT: core 审计
    "blush":                ("expression", "emotion"),         # EXT: 审计
    "blush_stickers":       ("expression", "emotion"),         # EXT: 审计
    "confused":             ("expression", "emotion"),         # EXT: 审计
    "crying":               ("expression", "emotion"),         # EXT: 审计
    "crying_with_eyes_open": ("expression", "eye_expression"), # EXT: 审计
    "embarrassed":          ("expression", "emotion"),         # EXT: 审计
    "expressionless":       ("expression", "emotion"),         # EXT: 审计
    "exhausted":            ("expression", "emotion"),         # EXT: 审计
    "grin":                 ("expression", "mouth"),           # EXT: 审计
    "laughing":             ("expression", "emotion"),         # EXT: 审计
    "light_frown":          ("expression", "emotion"),         # EXT: 审计
    "clenched_teeth":       ("expression", "mouth"),           # EXT: 审计
    "tongue_out":           ("expression", "mouth"),           # EXT: 审计
    "mouth_hold":           ("expression", "mouth"),           # EXT: 审计
    "one_eye_closed":       ("expression", "eye_expression"),  # EXT: 审计
    "wide-eyed":            ("expression", "eye_expression"),  # EXT: 审计
    "raised_eyebrows":      ("expression", "eye_expression"),  # EXT: 审计
    "constricted_pupils":   ("expression", "eye_expression"),  # EXT: 审计
    "slit_pupils":          ("expression", "eye_expression"),  # EXT: 审计
    "heart-shaped_pupils":  ("expression", "eye_expression"),  # EXT: 审计
    "star-shaped_pupils":   ("expression", "eye_expression"),  # EXT: 审计
    "symbol-shaped_pupils": ("expression", "eye_expression"),  # EXT: 审计
    "cumming":              ("expression", "ahegao"),          # EXT: 审计
})

# ── C6: composition ───────────────────────────────────────────────
C_CLASS.update({
    "profile":              ("composition", "camera_angle"),
    "pov":                  ("composition", "viewpoint"),
    "facing_viewer":        ("composition", "viewpoint"),
    # EXT: 审计
    "close-up":             ("composition", "framing"),        # EXT: 审计
    "full_body":            ("composition", "framing"),        # EXT: 审计
    "upper_body":           ("composition", "framing"),        # EXT: 审计
    "portrait":             ("composition", "framing"),        # EXT: 审计
    "knee_up":              ("composition", "camera_angle"),   # EXT: 审计
    "aerial":               ("composition", "camera_angle"),   # EXT: 审计
    "foreshortening":       ("composition", "camera_angle"),   # EXT: 审计 (绘画术语, 塞得进)
    "straight-on":          ("composition", "camera_angle"),   # EXT: 审计
    "isometric":            ("composition", "camera_angle"),   # EXT: 审计
    "top-down_bottom-up":   ("composition", "camera_angle"),   # EXT: 审计
    "selfie":               ("composition", "viewpoint"),      # EXT: 审计
    "multiple_views":       ("composition", "shot_type"),      # EXT: 审计
    "solo_focus":           ("composition", "focus"),          # EXT: 审计
    "male_focus":           ("composition", "focus"),          # EXT: 审计
    "negative_space":       ("composition", "focus"),          # EXT: 审计
    "feet_out_of_frame":    ("composition", "framing"),        # EXT: 审计 (D-class 保护, 原错分 object/prop)
    "foot_out_of_frame":    ("composition", "framing"),        # EXT: 审计
    "head_out_of_frame":    ("composition", "framing"),        # EXT: 审计
    "out_of_frame":         ("composition", "framing"),        # EXT: 审计
})

# ── C7: scene ─────────────────────────────────────────────────────
C_CLASS.update({
    "day":                  ("scene",    "time_of_day"),
    "night":                ("scene",    "time_of_day"),
    "window":               ("scene",    "setting_detail"),
    "bed":                  ("scene",    "setting_detail"),
    "chair":                ("scene",    "setting_detail"),
    "pillow":               ("scene",    "setting_detail"),
    # EXT: 审计
    "sunset":               ("scene",    "time_of_day"),       # EXT: 审计
    "sunlight":             ("scene",    "time_of_day"),       # EXT: 审计
    "dusk":                 ("scene",    "time_of_day"),       # EXT: 审计
    "twilight":             ("scene",    "time_of_day"),       # EXT: 审计
    "noon":                 ("scene",    "time_of_day"),       # EXT: 审计
    "night_sky":            ("scene",    "time_of_day"),       # EXT: 审计
    "starry_sky":           ("scene",    "time_of_day"),       # EXT: 审计
    "dappled_sunlight":     ("scene",    "time_of_day"),       # EXT: 审计
    "blue_sky":             ("scene",    "weather"),           # EXT: 审计
    "cloudy_sky":           ("scene",    "weather"),           # EXT: 审计
    "rain":                 ("scene",    "weather"),           # EXT: 审计
    "snow":                 ("scene",    "weather"),           # EXT: 审计
    "fog":                  ("scene",    "weather"),           # EXT: 审计
    "bedroom":              ("scene",    "location"),          # EXT: 审计
    "classroom":            ("scene",    "location"),          # EXT: 审计
    "bathroom":             ("scene",    "location"),          # EXT: 审计
    "beach":                ("scene",    "location"),          # EXT: 审计
    "city":                 ("scene",    "location"),          # EXT: 审计
    "castle":               ("scene",    "location"),          # EXT: 审计
    "bridge":               ("scene",    "location"),          # EXT: 审计
    "apartment":            ("scene",    "location"),          # EXT: 审计
    "desk":                 ("scene",    "setting_detail"),     # EXT: 审计
    "door":                 ("scene",    "setting_detail"),     # EXT: 审计
    "mirror":               ("scene",    "setting_detail"),     # EXT: 审计
    "curtain":              ("scene",    "setting_detail"),     # EXT: 审计
    "curtains":             ("scene",    "setting_detail"),     # EXT: 审计
    "couch":                ("scene",    "setting_detail"),     # EXT: 审计
    "sofa":                 ("scene",    "setting_detail"),     # EXT: 审计
    "stairs":               ("scene",    "setting_detail"),     # EXT: 审计
    "sliding_doors":        ("scene",    "setting_detail"),     # EXT: 审计
    "brick_wall":           ("scene",    "setting_detail"),     # EXT: 审计
    "checkered_floor":      ("scene",    "setting_detail"),     # EXT: 审计
    "lamppost":             ("scene",    "setting_detail"),     # EXT: 审计
    "on_floor":             ("scene",    "setting_detail"),     # EXT: 审计
    "bath":                 ("scene",    "setting_detail"),     # EXT: 审计
    "indoors":              ("scene",    "indoor_outdoor"),     # EXT: 审计
    "outdoors":             ("scene",    "indoor_outdoor"),     # EXT: 审计
    "outdoor":              ("scene",    "indoor_outdoor"),     # EXT: 审计
    "christmas":            ("scene",    "event"),              # EXT: 审计
    "halloween":            ("scene",    "event"),              # EXT: 审计
    "new_year":             ("scene",    "event"),              # EXT: 审计
    "valentine":            ("scene",    "event"),              # EXT: 审计
    "fireworks":            ("scene",    "event"),              # EXT: 审计
    "birthday":             ("scene",    "event"),              # EXT: 审计
})

# ── C8: lighting ──────────────────────────────────────────────────
C_CLASS.update({
    "sparkle":              ("lighting", "light_effect"),
    "glowing":              ("lighting", "light_effect"),
    "shadow":               ("lighting", "shadow"),
    "shiny":                ("lighting", "light_quality"),
    # EXT: 审计
    "backlighting":         ("lighting", "light_quality"),     # EXT: 审计
    "backlight":            ("lighting", "artificial_light"),   # EXT: 审计
    "neon":                 ("lighting", "artificial_light"),   # EXT: 审计
    "lens_flare":           ("lighting", "light_effect"),       # EXT: 审计
    "caustics":             ("lighting", "light_effect"),       # EXT: 审计
    "light_particles":      ("lighting", "light_effect"),       # EXT: 审计
    "light_rays":           ("lighting", "light_effect"),       # EXT: 审计
    "glowing_eye":          ("lighting", "light_effect"),       # EXT: 审计
    "halo":                 ("lighting", "light_effect"),       # EXT: 审计
    "mechanical_halo":      ("lighting", "light_effect"),       # EXT: 审计
    "luminous":             ("lighting", "light_quality"),      # EXT: 审计
    "silhouette":           ("lighting", "shadow"),             # EXT: 审计
})

# ── C9: object ────────────────────────────────────────────────────
C_CLASS.update({
    "weapon":               ("object",   "weapon"),
    "bag":                  ("object",   "prop"),
    "heart":                ("object",   "prop"),
    "bell":                 ("object",   "prop"),
    "chain":                ("object",   "prop"),
    "stuffed_toy":          ("object",   "prop"),
    "rose":                 ("object",   "nature_element"),
    "petals":               ("object",   "nature_element"),
    "animal":               ("object",   "animal"),
    # EXT: 审计
    "backpack":             ("object",   "prop"),               # EXT: 审计
    "book":                 ("object",   "held_item"),          # EXT: 审计
    "book_stack":           ("object",   "prop"),               # EXT: 审计
    "bookshelf":            ("object",   "prop"),               # EXT: 审计
    "camera":               ("object",   "electronics"),        # EXT: 审计
    "cellphone":            ("object",   "electronics"),        # EXT: 审计
    "smartphone":           ("object",   "electronics"),        # EXT: 审计
    "computer":             ("object",   "electronics"),        # EXT: 审计
    "television":           ("object",   "electronics"),        # EXT: 审计
    "earphones":            ("object",   "electronics"),        # EXT: 审计
    "headphones":           ("object",   "electronics"),        # EXT: 审计 (原错分 object/instrument)
    "handheld_game_console": ("object",  "electronics"),        # EXT: 审计
    "microphone":           ("object",   "instrument"),         # EXT: 审计
    "guitar":               ("object",   "instrument"),         # EXT: 审计
    "musical_note":         ("object",   "instrument"),         # EXT: 审计
    "cup":                  ("object",   "held_item"),          # EXT: 审计
    "candle":               ("object",   "prop"),               # EXT: 审计
    "cigarette":            ("object",   "held_item"),          # EXT: 审计
    "bottle":               ("object",   "prop"),               # EXT: 审计
    "bowl":                 ("object",   "prop"),               # EXT: 审计
    "lantern":              ("object",   "prop"),               # EXT: 审计
    "closed_umbrella":      ("object",   "prop"),               # EXT: 审计
    "gun":                  ("object",   "weapon"),             # EXT: 审计
    "sword":                ("object",   "weapon"),             # EXT: 审计
    "katana":               ("object",   "weapon"),             # EXT: 审计
    "knife":                ("object",   "weapon"),             # EXT: 审计
    "dagger":               ("object",   "weapon"),             # EXT: 审计
    "axe":                  ("object",   "weapon"),             # EXT: 审计
    "hammer":               ("object",   "weapon"),             # EXT: 审计
    "arrow":                ("object",   "weapon"),             # EXT: 审计
    "assault_rifle":        ("object",   "weapon"),             # EXT: 审计
    "huge_weapon":          ("object",   "weapon"),             # EXT: 审计
    "arm_cannon":           ("object",   "weapon"),             # EXT: 审计
    "car":                  ("object",   "vehicle"),            # EXT: 审计
    "motorcycle":           ("object",   "vehicle"),            # EXT: 审计
    "airplane":             ("object",   "vehicle"),            # EXT: 审计
    "ship":                 ("object",   "vehicle"),            # EXT: 审计
    "abyssal_ship":         ("object",   "vehicle"),            # EXT: 审计
    "cat":                  ("object",   "animal"),             # EXT: 审计
    "dog":                  ("object",   "animal"),             # EXT: 审计
    "bird":                 ("object",   "animal"),             # EXT: 审计
    "butterfly":            ("object",   "animal"),             # EXT: 审计
    "fish":                 ("object",   "animal"),             # EXT: 审计
    "rabbit":               ("object",   "animal"),             # EXT: 审计
    "horse":                ("object",   "animal"),             # EXT: 审计
    "dragon":               ("object",   "animal"),             # EXT: 审计
    "frog":                 ("object",   "animal"),             # EXT: 审计
    "mouse":                ("object",   "animal"),             # EXT: 审计
    "penguin":              ("object",   "animal"),             # EXT: 审计
    "monster":              ("object",   "animal"),             # EXT: 审计 (C10 overrides as character/species)
    "ghost":                ("object",   "animal"),             # EXT: 审计 (C10 overrides as character/species)
    "fairy":                ("object",   "animal"),             # EXT: 审计 (C10 overrides as character/species)
    "flower":               ("object",   "nature_element"),     # EXT: 审计
    "grass":                ("object",   "nature_element"),     # EXT: 审计
    "cloud":                ("object",   "nature_element"),     # EXT: 审计
    "crystal":              ("object",   "nature_element"),     # EXT: 审计
    "fire":                 ("object",   "nature_element"),     # EXT: 审计
    "gem":                  ("object",   "nature_element"),     # EXT: 审计
    "bubble":               ("object",   "nature_element"),     # EXT: 审计
    "cherry_blossoms":      ("object",   "nature_element"),     # EXT: 审计
    "maple_leaf":           ("object",   "nature_element"),     # EXT: 审计
    "christmas_tree":       ("object",   "nature_element"),     # EXT: 审计
    "beachball":            ("object",   "prop"),               # EXT: 审计
    "beach_umbrella":       ("object",   "prop"),               # EXT: 审计
    "flag_print":           ("object",   "prop"),               # EXT: 审计
    "playing_card":         ("object",   "prop"),               # EXT: 审计
    "trading_card":         ("object",   "prop"),               # EXT: 审计
    "id_card":              ("object",   "prop"),               # EXT: 审计
    "cardboard_box":        ("object",   "prop"),               # EXT: 审计
    "bed_sheet":            ("object",   "prop"),               # EXT: 审计
    "disposable_cup":       ("object",   "prop"),               # EXT: 审计
    "drinking_glass":       ("object",   "prop"),               # EXT: 审计
    "drinking_straw":       ("object",   "prop"),               # EXT: 审计
    "chopsticks":           ("object",   "prop"),               # EXT: 审计
    "chalkboard":           ("object",   "prop"),               # EXT: 审计
    "bread":                ("object",   "food"),               # EXT: 审计
    "cake":                 ("object",   "food"),               # EXT: 审计
    "candy":                ("object",   "food"),               # EXT: 审计
    "chocolate":            ("object",   "food"),               # EXT: 审计
    "coffee":               ("object",   "food"),               # EXT: 审计
    "beer":                 ("object",   "food"),               # EXT: 审计
    "drink":                ("object",   "food"),               # EXT: 审计
    "food":                 ("object",   "food"),               # EXT: 审计
    "condom_wrapper":       ("object",   "sex_toy"),            # EXT: 审计
    "used_condom":          ("object",   "sex_toy"),            # EXT: 审计
    "dildo":                ("object",   "sex_toy"),            # EXT: 审计
    "vibrator":             ("object",   "sex_toy"),            # EXT: 审计
})

# ── C10: character ────────────────────────────────────────────────
C_CLASS.update({
    "hetero":               ("character", "gender"),
    "pokemon":              ("character", "franchise"),
    "hakurei_reimu":        ("character", "identity"),
    "kirisame_marisa":      ("character", "identity"),
    # EXT: 审计
    "1boy":                 ("character", "subject_count"),    # EXT: core 审计
    "1girl":                ("character", "subject_count"),    # EXT: core 审计
    "2boys":                ("character", "subject_count"),    # EXT: core 审计
    "2girls":               ("character", "subject_count"),    # EXT: core 审计
    "3boys":                ("character", "subject_count"),    # EXT: 审计
    "3girls":               ("character", "subject_count"),    # EXT: core 审计
    "4boys":                ("character", "subject_count"),    # EXT: 审计
    "4girls":               ("character", "subject_count"),    # EXT: core 审计
    "5boys":                ("character", "subject_count"),    # EXT: 审计
    "5girls":               ("character", "subject_count"),    # EXT: 审计
    "6+boys":               ("character", "subject_count"),    # EXT: 审计
    "6+girls":              ("character", "subject_count"),    # EXT: core 审计
    "multiple_boys":        ("character", "subject_count"),    # EXT: 审计
    "multiple_girls":       ("character", "subject_count"),    # EXT: 审计
    "solo":                 ("character", "subject_count"),    # EXT: 审计
    "bishounen":            ("character", "age_group"),        # EXT: 审计
    "loli":                 ("character", "age_group"),        # EXT: 审计
    "shota":                ("character", "age_group"),        # EXT: 审计
    "crossdressing":        ("character", "gender"),           # EXT: 审计
    "futanari":             ("character", "gender"),           # EXT: 审计
    "yaoi":                 ("character", "gender"),           # EXT: 审计
    "yuri":                 ("character", "gender"),           # EXT: 审计
    "angel":                ("character", "role"),             # EXT: 审计
    "elf":                  ("character", "species"),          # EXT: 审计
    "giant":                ("character", "species"),          # EXT: 审计
    "nekomimi":             ("character", "species"),          # EXT: 审计
    "mermaid":              ("character", "species"),          # EXT: 审计 (was object/animal — wrong)
    "cyborg":               ("character", "species"),          # EXT: 审计
    "maid":                 ("character", "role"),             # EXT: 审计
    "knight":               ("character", "role"),             # EXT: 审计
    "nun":                  ("character", "role"),             # EXT: 审计
    "ninja":                ("character", "role"),             # EXT: 审计
    "miko":                 ("character", "role"),             # EXT: 审计
    "magical_girl":         ("character", "role"),             # EXT: 审计
    "military":             ("character", "role"),             # EXT: 审计
    "assassin":             ("character", "role"),             # EXT: 审计
    "goddess":              ("character", "role"),             # EXT: 审计
    "incubus":              ("character", "role"),             # EXT: 审计
    "genshin_impact":       ("character", "franchise"),        # EXT: 审计 (原错分各种类)
    "arknights":            ("character", "franchise"),        # EXT: 审计
    "azur_lane":            ("character", "franchise"),        # EXT: 审计
    "blue_archive":         ("character", "franchise"),        # EXT: 审计
    "hololive":             ("character", "franchise"),        # EXT: 审计
    "idolmaster":           ("character", "franchise"),        # EXT: 审计
    "fate/grand_order":     ("character", "franchise"),        # EXT: 审计 (zh_gloss 机翻污染, 不处理)
    "fate/stay_night":      ("character", "franchise"),        # EXT: 审计
    "honkai_impact_3rd":    ("character", "franchise"),        # EXT: 审计
    "fire_emblem":          ("character", "franchise"),        # EXT: 审计 (原错分 object/nature_element)
    "hatsune_miku":         ("character", "identity"),         # EXT: 审计 (原错分 clothing/headwear)
})

# ── C11: style ────────────────────────────────────────────────────
C_CLASS.update({
    "sketch":               ("style",    "art_medium"),
    # EXT: 审计
    "3d":                   ("style",    "art_medium"),        # EXT: core 审计
    "anime":                ("style",    "art_style"),         # EXT: 审计
    "photo":                ("style",    "art_medium"),        # EXT: 审计
    "photorealistic":       ("style",    "art_style"),         # EXT: 审计
    "realistic":            ("style",    "art_style"),         # EXT: 审计
    "illustration":         ("style",    "art_medium"),        # EXT: 审计
    "concept_art":          ("style",    "art_medium"),        # EXT: 审计
    "oil_painting":         ("style",    "art_medium"),        # EXT: 审计
    "painting":             ("style",    "art_medium"),        # EXT: 审计
    "lineart":              ("style",    "rendering"),         # EXT: 审计
    "crosshatching":        ("style",    "rendering"),         # EXT: 审计
    "anime_coloring":       ("style",    "rendering"),         # EXT: 审计
    "motion_lines":         ("style",    "rendering"),         # EXT: 审计
    "speed_lines":          ("style",    "rendering"),         # EXT: 审计
    "translucent":          ("style",    "rendering"),         # EXT: 审计
    "bokeh":                ("style",    "rendering"),         # EXT: 审计
    "border":               ("style",    "art_style"),         # EXT: 审计
    "watermark":            ("style",    "art_style"),         # EXT: 审计
    "signature":            ("style",    "art_style"),         # EXT: 审计
    "text":                 ("style",    "art_style"),         # EXT: 审计
    "english_text":         ("style",    "art_style"),         # EXT: 审计
    "official_art":         ("style",    "art_style"),         # EXT: 审计
    "gothic_lolita":        ("style",    "aesthetic"),         # EXT: 审计
    "cyberpunk":            ("style",    "aesthetic"),         # EXT: 审计
    "vaporwave":            ("style",    "aesthetic"),         # EXT: 审计
    "retro_artstyle":       ("style",    "aesthetic"),         # EXT: 审计
    "colorful":             ("style",    "color_palette"),     # EXT: 审计
    "dark":                 ("style",    "color_palette"),     # EXT: 审计
    "flat_color":           ("style",    "color_palette"),     # EXT: 审计
    "gradient":             ("style",    "color_palette"),     # EXT: 审计 (D-class 保护)
    "greyscale":            ("style",    "color_palette"),     # EXT: 审计
    "monochrome":           ("style",    "color_palette"),     # EXT: 审计
    "high_contrast":        ("style",    "color_palette"),     # EXT: 审计
    "pastel_colors":        ("style",    "color_palette"),     # EXT: 审计
    "sepia":                ("style",    "color_palette"),     # EXT: 审计
})


# ============================================================================
# R-class: Regex Pattern Rules (EXT only)
# ============================================================================
# Applied AFTER A/B/C. For structured cases awkward to enumerate.
# All R-class rules are extensions (disabled in --strict).

R_CLASS = [
    # Subject count: 1boy, 1girl, 2boys, 3girls, 6+boys, etc.
    # 审计: core/common 中缺少 subject_count 规则, 此 regex 覆盖标准模式
    (re.compile(r'^\d+\+?(boy|girl)s?$'), "character", "subject_count"),
]


# ============================================================================
# D-class: Exclusion List
# ============================================================================
# Checked BEFORE A/B/C/R. Prevents known false matches.
# Format: en → (category, subcategory)
# - ("other", "") = explicitly keep as "other"
# - (cat, sub)   = redirect to correct classification

D_CLASS = {
    # ── Core documented exclusions ──
    "cat_ears":             ("clothing", "headwear"),       # NOT body/body_features
    "gloves_removed":       ("clothing", "clothing_state"), # NOT clothing/handwear
    "holding_cat":          ("pose",     "action"),         # NOT object/animal
    "no_humans":            ("other",    ""),               # negative description
    "no_background":        ("other",    ""),               # negative (would match _background)
    "monochrome_uniform":   ("other",    ""),               # means "solid color" not uniform

    # ── EXT: 审计发现的错分修复 ──
    # 审计发现 category 整体挂错, 与小类自相矛盾
    "green_background":     ("scene",    "background"),     # EXT: 审计 (原 body/body_features — 背景怎会是身体特征)
    "dark_background":      ("scene",    "background"),     # EXT: 审计 (原 body/body_features)
    "fighting_stance":      ("pose",     "body_pose"),      # EXT: 审计 (原 body/skin — 战斗姿态归皮肤)
    "hands_on_hips":        ("pose",     "gesture"),        # EXT: 审计 (原 body/body_features, 与 hand_on_hip 不一致)
    "feet_out_of_frame":    ("composition","framing"),      # EXT: 审计 (原 object/prop — 构图裁切概念)
    "fire_emblem":          ("character","franchise"),      # EXT: 审计 (原 object/nature_element — 游戏 IP)
    "headphones":           ("object",   "electronics"),    # EXT: 审计 (原 object/instrument — 耳机不是乐器)
    "hatsune_miku":         ("character","identity"),       # EXT: 审计 (原 clothing/headwear — 初音是角色)
    "gradient":             ("style",    "color_palette"),  # EXT: 审计 (原错误 gloss "人物倾斜", 分类本身正确但被 D 保护)
}


# ============================================================================
# Utility Functions
# ============================================================================

def load_json(path):
    with open(path, 'r', encoding='utf-8') as f:
        return json.load(f)


def save_json(path, data):
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def build_valid_subcats(taxonomy):
    valid = {}
    for cat, info in taxonomy['categories'].items():
        valid[cat] = set(info['subcategories'].keys())
    return valid


def load_reviewed_set():
    """Load the set of reviewed tag `en` keys from review_state.json."""
    if not os.path.exists(REVIEW_STATE_PATH):
        return set()
    state = load_json(REVIEW_STATE_PATH)
    return {en for en, entry in state.items() if isinstance(entry, dict) and entry.get("reviewed")}


def backup_tags():
    """Create a timestamped backup of tags.json. Returns backup path."""
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_path = os.path.join(SCRIPT_DIR, f"tags_backup_{ts}.json")
    import shutil
    shutil.copy2(TAGS_PATH, backup_path)
    return backup_path


# ============================================================================
# Core Classification Engine
# ============================================================================

def classify_one(en, valid_subcats, strict=False):
    """
    Classify a single tag by its `en` field.

    Execution order (per reclassify_rules.md):
      1. D-class check
      2. A-class (suffix)
      3. B-class (prefix)
      4. C-class (exact, OVERRIDES A/B)
      5. R-class (regex, EXT only)

    Returns (category, subcategory, rule_label) or (None, None, None).
    rule_label identifies the specific rule that fired, e.g. "A:_hair", "C:ahoge".
    """
    # ── Step 0: D-class ──
    if en in D_CLASS:
        cat, sub = D_CLASS[en]
        if cat == "other":
            return (None, None, None)
        return (cat, sub, f"D:{en}")

    # ── Step 1-2: A-class then B-class; store result, don't return yet ──
    # (C-class will override if it matches)
    result = None

    for suffix, cat, sub in A_CLASS:
        if strict and suffix not in _STRICT_SUFFIXES:
            continue
        if en.endswith(suffix):
            result = (cat, sub, f"A:{suffix}")
            break

    if result is None:
        for prefix, cat, sub in B_CLASS:
            if en.startswith(prefix):
                result = (cat, sub, f"B:{prefix}")
                break

    # ── Step 3: C-class (OVERRIDES A/B) ──
    if en in C_CLASS:
        cat, sub = C_CLASS[en]
        result = (cat, sub, f"C:{en}")

    # ── Step 4: R-class (EXT only) ──
    if not strict:
        for pattern, cat, sub in R_CLASS:
            if pattern.match(en):
                result = (cat, sub, f"R:{pattern.pattern}")
                break

    return result if result is not None else (None, None, None)


def classify_tags(tags, taxonomy, reviewed_set, force=False, strict=False):
    """
    Classify tags in-place.

    Args:
        tags: list of tag dicts (mutated in-place)
        taxonomy: taxonomy dict
        reviewed_set: set of `en` keys that have been reviewed (skipped)
        force: if True, re-classify ALL unreviewed tags (not just "other")
        strict: if True, use only core documented rules

    Returns:
        changes: list of (en, old_cat, old_sub, new_cat, new_sub, rule_label)
        stats: dict
    """
    valid_subcats = build_valid_subcats(taxonomy)
    valid_cats = set(taxonomy['categories'].keys())
    changes = []
    stats = defaultdict(int)
    total = len(tags)

    for i, tag in enumerate(tags):
        if i % 5000 == 0 and i > 0:
            print(f"  ... processed {i}/{total} tags")

        en = tag['en']
        old_cat = tag.get('category', 'other')
        old_sub = tag.get('subcategory', '')

        # ── Guard: skip reviewed entries ──
        if en in reviewed_set:
            stats['skipped (reviewed)'] += 1
            continue

        # ── Guard: skip already-classified (unless --force) ──
        if not force and old_cat != 'other':
            stats['skipped (already classified)'] += 1
            continue

        new_cat, new_sub, rule = classify_one(en, valid_subcats, strict=strict)

        if new_cat is None:
            if old_cat == 'other':
                stats['no_match (stays other)'] += 1
            else:
                tag['category'] = 'other'
                tag['subcategory'] = ''
                changes.append((en, old_cat, old_sub, 'other', '', 'demoted'))
                stats['demoted to other'] += 1
            continue

        # ── Taxonomy validation ──
        if new_cat not in valid_cats:
            print(f"  WARNING: rule {rule} produced invalid category '{new_cat}' for '{en}' — rejecting")
            stats['rejected (invalid category)'] += 1
            # Fall to other
            tag['category'] = 'other'
            tag['subcategory'] = ''
            changes.append((en, old_cat, old_sub, 'other', '', 'rejected:bad_cat'))
            continue

        if new_sub and new_sub not in valid_subcats.get(new_cat, set()):
            print(f"  WARNING: rule {rule} produced invalid subcategory '{new_cat}/{new_sub}' for '{en}' — rejecting")
            stats['rejected (invalid subcategory)'] += 1
            tag['category'] = 'other'
            tag['subcategory'] = ''
            changes.append((en, old_cat, old_sub, 'other', '', 'rejected:bad_sub'))
            continue

        # ── Apply ──
        tag['category'] = new_cat
        tag['subcategory'] = new_sub
        changes.append((en, old_cat, old_sub, new_cat, new_sub, rule))
        stats[f'rule'] += 1

    return changes, stats


# ============================================================================
# Consistency Checks (post-classification)
# ============================================================================

def validate_all(tags, taxonomy):
    """Check all tags for invalid category/subcategory combos. Returns error list."""
    valid_subcats = build_valid_subcats(taxonomy)
    valid_cats = set(taxonomy['categories'].keys())
    errors = []
    for tag in tags:
        en = tag['en']
        cat = tag.get('category', '')
        sub = tag.get('subcategory', '')
        if cat == 'other':
            continue
        if cat not in valid_cats:
            errors.append(f"INVALID CATEGORY: '{en}' has category='{cat}'")
        elif sub and sub not in valid_subcats[cat]:
            errors.append(f"INVALID SUBCATEGORY: '{en}' has {cat}/{sub}")
    return errors


def check_near_duplicate_consistency(tags, taxonomy):
    """
    Check near-duplicate tags (singular/plural, minor variants) for
    classification consistency. Returns list of inconsistency reports.
    """
    valid_subcats = build_valid_subcats(taxonomy)

    # Known near-duplicate pairs to check
    pairs = [
        ("hand_on_hip", "hands_on_hips"),
        ("hand_on_own_hip", "hands_on_own_hips"),
        ("arm_behind_back", "arms_behind_back"),
        ("arm_behind_head", "arms_behind_head"),
        ("arm_up", "arms_up"),
        ("hand_up", "hands_up"),
        ("breast", "breasts"),
        ("nipple", "nipples"),
        ("areola", "areolae"),
        ("eyelash", "eyelashes"),
        ("eyebrow", "eyebrows"),
        ("fang", "fangs"),
        ("curtain", "curtains"),
        ("stair", "stairs"),
        ("petal", "petals"),
        ("frill", "frills"),
        ("button", "buttons"),
        ("stud", "studs"),
    ]

    # Build lookup
    tag_map = {t['en']: t for t in tags}
    inconsistencies = []

    for a, b in pairs:
        ta = tag_map.get(a)
        tb = tag_map.get(b)
        if not ta or not tb:
            continue
        ca = (ta.get('category', ''), ta.get('subcategory', ''))
        cb = (tb.get('category', ''), tb.get('subcategory', ''))
        if ca != cb and ca[0] != 'other' and cb[0] != 'other':
            inconsistencies.append(f"  {a} → {ca[0]}/{ca[1]}  vs  {b} → {cb[0]}/{cb[1]}")

    return inconsistencies


def compute_other_rate_by_tier(tags):
    """Compute 'other' rate by tier. Returns dict."""
    by_tier = defaultdict(lambda: {'total': 0, 'other': 0})
    for t in tags:
        tier = t.get('tier', 'longtail')
        by_tier[tier]['total'] += 1
        if t.get('category', 'other') == 'other':
            by_tier[tier]['other'] += 1
    return dict(by_tier)


# ============================================================================
# Reports
# ============================================================================

def print_report(stats, changes, total, reviewed_count):
    """Print classification report."""
    classified = stats.get('rule', 0)
    skipped_classified = stats.get('skipped (already classified)', 0)
    skipped_reviewed = stats.get('skipped (reviewed)', 0)
    no_match = stats.get('no_match (stays other)', 0)
    demoted = stats.get('demoted to other', 0)
    rejected = stats.get('rejected (invalid category)', 0) + stats.get('rejected (invalid subcategory)', 0)

    print()
    print("=" * 65)
    print("  Classification Report")
    print("=" * 65)
    print(f"  Total tags:               {total:>6}")
    print(f"  Skipped (reviewed):       {skipped_reviewed:>6}  [PROTECTED]")
    print(f"  Skipped (already class.): {skipped_classified:>6}")
    print(f"  Newly classified:         {classified:>6}")
    print(f"  Demoted to other:         {demoted:>6}")
    print(f"  Rejected (validation):    {rejected:>6}")
    print(f"  No rule matched:          {no_match:>6}  (stays other)")
    pct = (total - no_match) / total * 100 if total > 0 else 0
    print(f"  " + "-" * 53)
    print(f"  Coverage after run:       {pct:>5.1f}%")
    print()

    if changes:
        by_rule_type = defaultdict(int)
        for _, _, _, _, _, rule in changes:
            rule_type = rule.split(':')[0] if ':' in rule else rule
            by_rule_type[rule_type] += 1
        print(f"  Changes by rule tier:")
        for rt in ['D', 'A', 'B', 'C', 'R', 'demoted', 'rejected']:
            if by_rule_type.get(rt):
                print(f"    {rt}: {by_rule_type[rt]:>5}")

        by_cat = defaultdict(int)
        for _, _, _, new_cat, _, _ in changes:
            by_cat[new_cat] += 1
        print(f"\n  Changes by target category:")
        for cat, n in sorted(by_cat.items(), key=lambda x: -x[1]):
            print(f"    {cat:<20} {n:>6}")

    print("=" * 65)


def export_attribution(all_tags, path):
    """Export full attribution CSV: every tag → rule that classified it."""
    import csv
    with open(path, 'w', encoding='utf-8', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(["en", "category", "subcategory", "tier", "rule_label", "reviewed"])
        for t in all_tags:
            en = t['en']
            cat = t.get('category', 'other')
            sub = t.get('subcategory', '')
            tier = t.get('tier', '')
            reviewed = t.get('_reviewed', False)

            # Re-derive rule label for classified tags
            if cat == 'other':
                rule = '(other)'
            elif reviewed:
                rule = '(reviewed:manual)'  # human-classified, protected from rules
            else:
                _, _, rule = classify_one(en, build_valid_subcats(load_json(TAXONOMY_PATH)))
                if rule is None:
                    rule = '(no_rule_match)'

            writer.writerow([en, cat, sub, tier, rule, "yes" if reviewed else ""])

    print(f"  Attribution report saved to: {path}")


# ============================================================================
# CLI
# ============================================================================

def main():
    args = set(sys.argv[1:])
    dry_run = '--apply' not in args
    force = '--force' in args
    report_only = '--report' in args
    validate_only = '--validate' in args
    strict = '--strict' in args
    attribution_only = '--attribution' in args

    print("Loading taxonomy.json ...")
    taxonomy = load_json(TAXONOMY_PATH)
    print("Loading tags.json ...")
    tags = load_json(TAGS_PATH)
    print("Loading review_state.json ...")
    reviewed_set = load_reviewed_set()
    print(f"  Reviewed entries: {len(reviewed_set)}")

    # Merge reviewed status into tags for attribution export
    for t in tags:
        t['_reviewed'] = t['en'] in reviewed_set

    if validate_only:
        print("Validating all tags against taxonomy ...")
        errors = validate_all(tags, taxonomy)
        if errors:
            print(f"\n  {len(errors)} VALIDATION ERRORS:")
            for e in errors:
                print(f"  - {e}")
        else:
            print("  All tags pass taxonomy validation.")
        return

    if report_only:
        print_summary(tags, taxonomy, reviewed_set)
        return

    if attribution_only:
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        path = os.path.join(SCRIPT_DIR, f"attribution_report_{ts}.csv")
        export_attribution(tags, path)
        return

    mode_parts = []
    if strict:
        mode_parts.append("STRICT")
    if force:
        mode_parts.append("FORCE")
    else:
        mode_parts.append("other-only")
    if dry_run:
        mode_parts.append("DRY-RUN")
    else:
        mode_parts.append("APPLY")

    # Backup before apply
    if not dry_run:
        backup_path = backup_tags()
        print(f"\n  Backup saved to: {os.path.basename(backup_path)}")

    print(f"\nClassifying ... ({', '.join(mode_parts)})")
    work_tags = tags if not dry_run else deepcopy(tags)
    changes, stats = classify_tags(work_tags, taxonomy, reviewed_set, force=force, strict=strict)

    # ── Validation ──
    errors = validate_all(work_tags, taxonomy)
    if errors:
        print(f"\n  *** {len(errors)} VALIDATION ERRORS AFTER CLASSIFICATION ***")
        for e in errors[:20]:
            print(f"  - {e}")
        if len(errors) > 20:
            print(f"  ... and {len(errors) - 20} more")
        if not dry_run:
            print("  ABORTING: validation errors found. tags.json NOT modified.")
            return
    else:
        print("  Taxonomy validation: PASSED (0 invalid combos)")

    # ── Near-duplicate consistency ──
    print("\n  Checking near-duplicate consistency ...")
    dup_issues = check_near_duplicate_consistency(work_tags, taxonomy)
    if dup_issues:
        print(f"  {len(dup_issues)} inconsistencies found:")
        for issue in dup_issues:
            print(issue)
    else:
        print("  Near-duplicate consistency: PASSED")

    # ── Other rate by tier ──
    print("\n  Other rate by tier:")
    other_rates = compute_other_rate_by_tier(work_tags)
    for tier in ['core', 'common', 'longtail']:
        if tier in other_rates:
            r = other_rates[tier]
            pct = r['other'] / r['total'] * 100 if r['total'] > 0 else 0
            print(f"    {tier:<10} {r['other']:>5} / {r['total']:<6} other  ({pct:.1f}%)")

    # ── Main report ──
    print_report(stats, changes, len(work_tags), len(reviewed_set))

    if dry_run:
        print("\n  *** DRY-RUN: tags.json NOT modified. Use --apply to save. ***")
    else:
        if changes:
            # Remove temporary _reviewed field before saving
            clean_tags = []
            for t in work_tags:
                t_clean = {k: v for k, v in t.items() if k != '_reviewed'}
                clean_tags.append(t_clean)
            save_json(TAGS_PATH, clean_tags)
            print(f"\n  Saved {len(changes)} changes to tags.json")

            # Export attribution report
            ts = datetime.now().strftime("%Y%m%d_%H%M%S")
            attr_path = os.path.join(SCRIPT_DIR, f"attribution_report_{ts}.csv")
            # Re-load saved version for clean attribution
            saved_tags = load_json(TAGS_PATH)
            for t in saved_tags:
                t['_reviewed'] = t['en'] in reviewed_set
            export_attribution(saved_tags, attr_path)
        else:
            print("\n  No changes to save.")


def print_summary(tags, taxonomy, reviewed_set):
    """Print current classification coverage statistics."""
    total = len(tags)
    by_cat = defaultdict(int)
    other = 0
    empty_sub = 0
    reviewed_count = 0
    for t in tags:
        if t['en'] in reviewed_set:
            reviewed_count += 1
        cat = t.get('category', 'other')
        sub = t.get('subcategory', '')
        if cat == 'other':
            other += 1
        else:
            by_cat[cat] += 1
            if not sub:
                empty_sub += 1

    classified = total - other
    num_cats = len(taxonomy['categories'])
    num_subs = sum(len(v['subcategories']) for v in taxonomy['categories'].values())

    print()
    print("=" * 65)
    print("  Current Glossary Classification State")
    print("=" * 65)
    print(f"  Total tags:        {total:>6}")
    print(f"  Reviewed:          {reviewed_count:>6}  (from review_state.json)")
    print(f"  Classified:        {classified:>6}  ({classified/total*100:.1f}%)")
    print(f"  Other:             {other:>6}  ({other/total*100:.1f}%)")
    print(f"  Empty subcategory: {empty_sub:>6}  (category set, sub pending)")
    print(f"  Taxonomy:          {num_cats} categories, {num_subs} subcategories")
    print()
    print("  By category:")
    for cat, n in sorted(by_cat.items(), key=lambda x: -x[1]):
        bar = '#' * max(1, n * 40 // total)
        print(f"    {cat:<20} {n:>6}  {bar}")

    # Other rate by tier
    print("\n  Other rate by tier:")
    other_rates = compute_other_rate_by_tier(tags)
    for tier in ['core', 'common', 'longtail']:
        if tier in other_rates:
            r = other_rates[tier]
            pct = r['other'] / r['total'] * 100 if r['total'] > 0 else 0
            print(f"    {tier:<10} {r['other']:>5} / {r['total']:<6} other  ({pct:.1f}%)")

    print("=" * 65)


if __name__ == '__main__':
    main()
