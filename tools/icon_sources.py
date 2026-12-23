"""What tools/fetch_icons.py downloads: the pinned source commit, the repo path and
the SHA-256 of every sanitized icon."""

REPO = "Juknum/counter-strike-icons"
COMMIT = "211ef3eb1c1870299b82e4b28ff42f6ce2cba16d"
URL = "https://raw.githubusercontent.com/{repo}/{commit}/{path}"

# --------------------------------------------------------------- the pins
# key (the icon name used by the app) -> (repo path, SHA-256 of the
# SANITIZED file content). Computed against the pinned commit above;
# a mirror file whose sanitized content does not hash to its pin is
# skipped. Weapon keys double as file names in the equipment folder
# (knife_bayonet is stored as bayonet.svg upstream).
WEAPONS = {
    "ak47": ("cs2/panorama/images/icons/equipment/ak47.svg", "4ebbec557c6a6b750625ea6e08079a055eeed40689cbd33187da6b07263a5ff3"),
    "aug": ("cs2/panorama/images/icons/equipment/aug.svg", "fe50cb51a1f5df46c3792e50ca83728b44e9c466e38627192b8dadb9cc5fc5ed"),
    "awp": ("cs2/panorama/images/icons/equipment/awp.svg", "8f4eb6e372cf4e7fdc5370dcee56a3aacd90dbff1e98aaa1fa01c2ebf86b8ba8"),
    "bayonet": ("cs2/panorama/images/icons/equipment/bayonet.svg", "c1ffd390f6971bc523b949525ef867468ed3a9131000535e33a39e8cd62c9c03"),
    "bizon": ("cs2/panorama/images/icons/equipment/bizon.svg", "4cf91820ad38b9208763bb7c339f405d6979d4a64c533cb16cd669056a13e3ee"),
    "c4": ("cs2/panorama/images/icons/equipment/c4.svg", "4ccfa5c0b98f54e3815f92779814d5ef3ddb6f01d2f3ccebd049372efb2ee310"),
    "cz75a": ("cs2/panorama/images/icons/equipment/cz75a.svg", "12c8571eee9a75ad05e31e1950e7d710f05d801b8e321bfc5f2d9fcb8ea27f6f"),
    "deagle": ("cs2/panorama/images/icons/equipment/deagle.svg", "63e8a10e82ad3481e521f73f01ea60909beaf84bc87a75d4d963290903dfc531"),
    "decoy": ("cs2/panorama/images/icons/equipment/decoy.svg", "2d49015e12f7ad1217d89509fedd5801e0103c646a22d144509004147a3b67b0"),
    "elite": ("cs2/panorama/images/icons/equipment/elite.svg", "33fbe02110f808e282ec69b7188c920765fa440e1d6edaade013d0fcf5c76d7c"),
    "famas": ("cs2/panorama/images/icons/equipment/famas.svg", "66799da81aa5226a5b168b2a468e770cac80b9e81998ff39ceef321e5151aa1e"),
    "fiveseven": ("cs2/panorama/images/icons/equipment/fiveseven.svg", "a791524ecd0ab4975af47e68baed213e3eae047824d7b85a74d7be09ce3ec634"),
    "flashbang": ("cs2/panorama/images/icons/equipment/flashbang.svg", "bccb65a3452c6695a342654566510e6f20352d4449740ad477c2a4eeea3d3645"),
    "g3sg1": ("cs2/panorama/images/icons/equipment/g3sg1.svg", "01aed22afa2297aa983014297e4cc35617752ff7f0adfbf1441399d7fa9b962f"),
    "galilar": ("cs2/panorama/images/icons/equipment/galilar.svg", "71a918b27720c7936a945cd91f714c227a39a3274e67cfd6244af7ed2f5046ec"),
    "glock": ("cs2/panorama/images/icons/equipment/glock.svg", "d42c163ddad966974ed5a64b1838dec4d3d5990b403df8baaa51e89fd204ba4b"),
    "hegrenade": ("cs2/panorama/images/icons/equipment/hegrenade.svg", "8c33330ea8db7626d62fd6cd60139e2242be9e4b5adde54a5d43a967c462e479"),
    "hkp2000": ("cs2/panorama/images/icons/equipment/hkp2000.svg", "5a30f5c77188bdfe244acf7d29e2e6bba76fed20480e6cb369b9c09f030eab6f"),
    "incgrenade": ("cs2/panorama/images/icons/equipment/incgrenade.svg", "7c87dec72d1c0c622ba248fa88a6cd75f91671086a995e6a72201c9404a205d2"),
    "inferno": ("cs2/panorama/images/icons/equipment/inferno.svg", "8ac5d320eb44fd9659ed7f5c425946b95ba19569318e67515cb969c762dc51f5"),
    "knife": ("cs2/panorama/images/icons/equipment/knife.svg", "4f66b605decc6a3ace5bf04fbeafaac7367331bb24e51d4efc28515fdf42b200"),
    "knife_bayonet": ("cs2/panorama/images/icons/equipment/bayonet.svg", "c1ffd390f6971bc523b949525ef867468ed3a9131000535e33a39e8cd62c9c03"),
    "knife_butterfly": ("cs2/panorama/images/icons/equipment/knife_butterfly.svg", "1cc946389c2469369924b10f9f34e406f9e6023d3e25410cd7728a0136463a40"),
    "knife_canis": ("cs2/panorama/images/icons/equipment/knife_canis.svg", "ff8936543e17b63bced0820fd84a4e9c916814a4578ae821d5431759741c8112"),
    "knife_cord": ("cs2/panorama/images/icons/equipment/knife_cord.svg", "2bd858268718fd016a7a1aad5651472d535810b9f6e8d8ba5f80da2710166f42"),
    "knife_css": ("cs2/panorama/images/icons/equipment/knife_css.svg", "164a8338f461c295986b5c730314dbd1afc323a45dfdfc628bd64675202835fe"),
    "knife_falchion": ("cs2/panorama/images/icons/equipment/knife_falchion.svg", "00f253fbf86d47459df3dd702ca9c399da32bab61d33f044348b4934d841a2c2"),
    "knife_flip": ("cs2/panorama/images/icons/equipment/knife_flip.svg", "696e265ccb145f44241639305df97e998ce0fed92728f45163d840d74145a6d1"),
    "knife_gut": ("cs2/panorama/images/icons/equipment/knife_gut.svg", "8d3212641c3cd64e1caf6fa279423806bbb899aca45824a13b4b31193710468f"),
    "knife_gypsy_jackknife": ("cs2/panorama/images/icons/equipment/knife_gypsy_jackknife.svg", "693d06a6a743eb79ceedbc44bd24aee4a4844f64f063f00d2459ee58479eb496"),
    "knife_karambit": ("cs2/panorama/images/icons/equipment/knife_karambit.svg", "407bda1775193c4e8817714549f43c336e476f699f7d85eca7e9460351c4da81"),
    "knife_m9_bayonet": ("cs2/panorama/images/icons/equipment/knife_m9_bayonet.svg", "8f3c6afec58eede891cc88ac36d32151ae296cb82ab7104365ebffa3f2599273"),
    "knife_outdoor": ("cs2/panorama/images/icons/equipment/knife_outdoor.svg", "ccbed82b39b199d7d3b0bf5403a481a7df7bc04d0d4b467008ebc1208c28c890"),
    "knife_push": ("cs2/panorama/images/icons/equipment/knife_push.svg", "43f1f4b547adbbacfb533312cb82aefd54463d42ec098530a31aaddb6b52faba"),
    "knife_skeleton": ("cs2/panorama/images/icons/equipment/knife_skeleton.svg", "c8be9446f4321b6b661483e348b01ad15eac74b260f14d12353a2dfe3e5f2e69"),
    "knife_stiletto": ("cs2/panorama/images/icons/equipment/knife_stiletto.svg", "85a9daa49cc4bd07bf532faaa6fbcdb2c82da7894462423a402d672dd51a5629"),
    "knife_survival_bowie": ("cs2/panorama/images/icons/equipment/knife_survival_bowie.svg", "d4df73536257bcda3352b57d7e4b014cfc048fb07213dfafb62474193cd983ec"),
    "knife_t": ("cs2/panorama/images/icons/equipment/knife_t.svg", "82d3e87fb255f8ec959d7df3079aea5c03ee8c6d9ca8ac8279b710fad404ca5a"),
    "knife_tactical": ("cs2/panorama/images/icons/equipment/knife_tactical.svg", "5548bf90d42a9762cf5c89e3a7e513a7a53453d8fc6a5952949a6b51ef1a9d96"),
    "knife_ursus": ("cs2/panorama/images/icons/equipment/knife_ursus.svg", "3f39a5490f9a034420b800c96d8705d7fcb96a28f961bcede2f5000ef895ed47"),
    "knife_widowmaker": ("cs2/panorama/images/icons/equipment/knife_widowmaker.svg", "c7c28920eb9ea22a40a9edea9cc800cfa64fdc1cd5128358e1ace74fdddf6b97"),
    "m249": ("cs2/panorama/images/icons/equipment/m249.svg", "95ceaeec62040c9ebe7ba657301f9612d4b853041cc4d26ab126c6444a009058"),
    "m4a1": ("cs2/panorama/images/icons/equipment/m4a1.svg", "3f651613fa8b77e458cb7486d8742ee52abb14f6abcb1d20d44816fcded19365"),
    "m4a1_silencer": ("cs2/panorama/images/icons/equipment/m4a1_silencer.svg", "d0e798f7ec470d91fbc91f5cece25bac3642e7fe88f30b8d7e6130e3fa14c70b"),
    "m4a1_silencer_off": ("cs2/panorama/images/icons/equipment/m4a1_silencer_off.svg", "f523c16456c5991268ef407b6f4783ee9e0810074c2d88dc00a9e29257c3a1b3"),
    "mac10": ("cs2/panorama/images/icons/equipment/mac10.svg", "fbb580af1646c5211c18190997376ebe7dfdc109966431246eaaae1da7cb13c6"),
    "mag7": ("cs2/panorama/images/icons/equipment/mag7.svg", "60ad03c4ee0eab30648eb9e0c2866d15ed9513cb0947c40b9589c9a0a39755ba"),
    "molotov": ("cs2/panorama/images/icons/equipment/molotov.svg", "bb4b5a04eefa1f4cbe7312969a09d2dc70dd2c2cc02b9938fa8e48c0ea4a2a4d"),
    "mp5sd": ("cs2/panorama/images/icons/equipment/mp5sd.svg", "b890f1216072e3dd9f5e81fe5d8eda6f5945be221a4c9c0b377aae7f1cee0ade"),
    "mp7": ("cs2/panorama/images/icons/equipment/mp7.svg", "84d86d87b5d16c1f932ccb1bae3f383b40c4e1537fa9b48c1303047219f725d5"),
    "mp9": ("cs2/panorama/images/icons/equipment/mp9.svg", "81ca6e4e50fab15d217999b6ea71667448b27f18ffd76e6e9bcb9364a123a029"),
    "negev": ("cs2/panorama/images/icons/equipment/negev.svg", "fe8e00b7652558f6896750016cdf6e6f321ca62af850b55e38ce3dd24ed926b8"),
    "nova": ("cs2/panorama/images/icons/equipment/nova.svg", "0afa2891f59530722c2be652d25c4c45d89e3520f33a2732cdd988fee97a0c18"),
    "p250": ("cs2/panorama/images/icons/equipment/p250.svg", "4146f2447b35b77e702d0cf3112498c6b4c30bc51e15eebb5301e940af1da0f7"),
    "p90": ("cs2/panorama/images/icons/equipment/p90.svg", "ef4cf874c92b5b6a86cf35fe446c92802d88d973e941eb75e7e2b941d9debcc0"),
    "revolver": ("cs2/panorama/images/icons/equipment/revolver.svg", "b7824fc557007c4e9c83a468a120bceadfaa47e6808568a7855ccda2c05bf985"),
    "sawedoff": ("cs2/panorama/images/icons/equipment/sawedoff.svg", "1953e8705abd089b0f0539bdfff11cdbf95a00853f687a960d2a6e91faff7d86"),
    "scar20": ("cs2/panorama/images/icons/equipment/scar20.svg", "f0f4b06db5cbd95d69fe8ff263497e6129a134e18744f32a121826f58992364e"),
    "sg556": ("cs2/panorama/images/icons/equipment/sg556.svg", "153f8e10f9497ee809a97de4377597ae7724cee8f630e34ccb2e29d89968d2c7"),
    "smokegrenade": ("cs2/panorama/images/icons/equipment/smokegrenade.svg", "fdf505befaa9d3dbf04d27204088b93e5941ba62ed8744e9675c907aa69056f9"),
    "ssg08": ("cs2/panorama/images/icons/equipment/ssg08.svg", "6289921cc5d649232aab51e893d4df0c380fd71c8886f164353745bbcba721bf"),
    "taser": ("cs2/panorama/images/icons/equipment/taser.svg", "fcb450da4d72434a108b48d285ff36cd69452b3a099700e8f14de9a248aaa3cf"),
    "tec9": ("cs2/panorama/images/icons/equipment/tec9.svg", "7711a631a3ea02784cd066d96a0cb3e1d3d35c76e87f048536f9bde68abdc25b"),
    "ump45": ("cs2/panorama/images/icons/equipment/ump45.svg", "ed95a55344a9c2e7b2e80909d00bff1d70813ace6d3744a2880c15c518434a13"),
    "usp_silencer": ("cs2/panorama/images/icons/equipment/usp_silencer.svg", "0738b53f2350e419e0a20bb49c4600687120c43671e162557887ab2cdbb01ef9"),
    "usp_silencer_off": ("cs2/panorama/images/icons/equipment/usp_silencer_off.svg", "6af9e2e9a63e4fea8abccde07abccd6d1eada81c25374ce199368ae863b8403c"),
    "world": ("cs2/panorama/images/icons/equipment/world.svg", "bdd3edc2c08d461a950b33325066965bcabb854f82393aec13c646914a22394e"),
    "xm1014": ("cs2/panorama/images/icons/equipment/xm1014.svg", "4187fc47b71aa528ab463183a2b221f3efc3249a7f227673fab406dc6646adf0"),
}

# status icons: app key -> (repo path, sha256); IMAGE_FILE keeps the
# file stem for the game source (the .vsvg_c name inside the VPK)
IMAGES = {
    "headshot": ("cs2/panorama/images/hud/deathnotice/icon_headshot.svg", "2a0d2571886c9f035568840be2194090eedf6f5291c583f6d9c9c6f785c0d60a"),
    "skull": ("cs2/panorama/images/icons/ui/kill.svg", "df9d37b0ddd4e5188ed7d05674a776f179c90632befeb2781101664ee9f43ba7"),
    "domination": ("cs2/panorama/images/hud/deathnotice/domination.svg", "89d45f6b22476ac42e9524bd53159e82425d16f36d3cedd1f7db45c6bb47e428"),
    "defuse": ("cs2/panorama/images/icons/equipment/defuser.svg", "9810a89c92279b7eeeb1837d16a0a9a7a782114fb8e23aeb5d48872146bdf3be"),
    "bomb": ("cs2/panorama/images/icons/equipment/c4.svg", "4ccfa5c0b98f54e3815f92779814d5ef3ddb6f01d2f3ccebd049372efb2ee310"),
    "bomb_explode": ("cs2/panorama/images/icons/equipment/planted_c4.svg", "2d172231187564d834a007992f3495b8bbc00980aef0a3bdb983a68ab6538005"),
    "timer": ("cs2/panorama/images/icons/ui/timer.svg", "d06df0947bbe80da78cd4ce850c609cb53538f5deb4642d8c95681fc757656fb"),
    "hourglass": ("cs2/panorama/images/icons/ui/hourglass.svg", "82ae926a65c8073b5398d6467c51395843d79635d9075b125a72462a711ec68e"),
    "wallbang": ("cs2/panorama/images/hud/deathnotice/penetrate.svg", "d77fa079170730bddd5c726a555ac5a71870fcb9ab93347b156733c1a00d993a"),
    "noscope": ("cs2/panorama/images/hud/deathnotice/noscope.svg", "52922c30fba828c95143e962a51ad02804d3e41199094e3cc3baa3c4b8835a53"),
    "smoke_kill": ("cs2/panorama/images/hud/deathnotice/smoke_kill.svg", "f80d28c7152f096a6156dd0fe34397ea6bb832097082d8c81205f68fa7ae5c60"),
    "flashed_kill": ("cs2/panorama/images/hud/deathnotice/blind_kill.svg", "b0558ab8805fb6bc505ba0f65e64d0dd0b4cc786be376ede270cc635cc1d7f92"),
    "suicide": ("cs2/panorama/images/hud/deathnotice/icon_suicide.svg", "d3a669dc7b9a93ea773533d724875698f186c3cfe736f3af26550bfd3e3e9c2b"),
    "blind": ("cs2/panorama/images/hud/deathnotice/blind_kill.svg", "b0558ab8805fb6bc505ba0f65e64d0dd0b4cc786be376ede270cc635cc1d7f92"),
    "burning": ("cs2/panorama/images/icons/equipment/incgrenade.svg", "7c87dec72d1c0c622ba248fa88a6cd75f91671086a995e6a72201c9404a205d2"),
    "health": ("cs2/panorama/images/icons/ui/health.svg", "97b7cbe1fb7421b34208138588003fa04450eaaeacbe763e143bbea4d5fe2a5f"),
    "armor_full": ("cs2/panorama/images/hud/teamcounter/armor.svg", "6a3ffa3d65362e8c31a5928d8f31fe930225884b31a8716aedb1c82a3e4ea6d5"),
    "armor_half": ("cs2/panorama/images/hud/teamcounter/armor.svg", "6a3ffa3d65362e8c31a5928d8f31fe930225884b31a8716aedb1c82a3e4ea6d5"),
    "armor_half_helmet": ("cs2/panorama/images/hud/teamcounter/armor_helmet.svg", "40f33f2d7eec99e230ed58ce5a336e1213d7be1344ea29daff3c23cffdda3c12"),
    "armor_helmet": ("cs2/panorama/images/hud/teamcounter/armor_helmet.svg", "40f33f2d7eec99e230ed58ce5a336e1213d7be1344ea29daff3c23cffdda3c12"),
}

WEAPON_SHA = {k: s for k, (_p, s) in WEAPONS.items()}
IMAGE_SHA = {k: s for k, (_p, s) in IMAGES.items()}
ICON_PATH = {k: p for k, (p, _s) in {**WEAPONS, **IMAGES}.items()}
IMAGE_FILE = {k: p.rsplit('/', 1)[-1][:-4] for k, (p, _s) in IMAGES.items()}
