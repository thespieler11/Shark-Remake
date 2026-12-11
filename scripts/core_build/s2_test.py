# NOV7 PROMOTED CANDIDATE: approved GW43 + DS41 fixed-duration roll; no MC44.
# Stage 2: gameplay Blueprints (GameMode, Diver, Shark, Spear, Boat, Fish, HUD) built through the 5.8 graph API
# --- Clean-room dynamic path bindings (auto-injected, zero hardcoded user paths) ---
import os as _cr_os
from pathlib import Path as _CRPath
_CR_REPO = _CRPath(_cr_os.environ.get("SHARK_REPO_ROOT", _CRPath(__file__).resolve().parents[2])).resolve()
_CR_WORK = _CRPath(_cr_os.environ.get("SHARK_WORK_DIR", _CR_REPO / "build")).resolve()
_CR_CB   = (_CR_REPO / "scripts" / "core_build").resolve()
_CR_LV   = (_CR_REPO / "scripts" / "levels").resolve()
_CR_SRC  = _CRPath(_cr_os.environ.get("SHARK_BUILD_SRC", _CR_WORK / "src")).resolve()
_CR_PROC = _CRPath(_cr_os.environ.get("SHARK_PROCEDURAL_DIR", _CR_WORK / "procedural")).resolve()
_CR_PROJ = _CRPath(_cr_os.environ.get("SHARK_PROJECT_DIR", _CR_WORK / "SharkRemake")).resolve()
_CR_LOGS = (_CR_WORK / "logs").resolve()
_CR_LOGS.mkdir(parents=True, exist_ok=True)
# -----------------------------------------------------------------------------------
import unreal, os, json, sys, traceback, math, re
sys.path.insert(0, str(_CR_CB))
import dsl
from dsl import *
# fix36 mods: data-driven registry (built-ins + <Project>/Mods/*/mod.json), validated before the build
import mod_registry as MODREG36, mod_assets as MODAS36
# SP30 sharkpick: shark_rules.json (core_build/shark_rules.json when promoted, else core_build/staged/shark_rules.json)
SP30_RULES = next(p_ for p_ in (str(_CR_CB / "shark_rules.json"), str(_CR_CB / "shark_rules.json")) if os.path.exists(p_))
SP30_J = json.load(open(SP30_RULES, encoding='utf-8-sig'))   # file written by PowerShell (BOM)
SP30_LBL = {'blue': 'BLUE SHARK', 'bull': 'BULL SHARK', 'hammer': 'HAMMERHEAD', 'lemon': 'LEMON SHARK', 'mako': 'MAKO', 'megalodon': 'MEGALODON', 'tiger': 'TIGER SHARK', 'white': 'GREAT WHITE', 'wtip': 'WHITETIP'}
SP30_UI = [(s_, SP30_LBL.get(s_, s_.upper())) for s_ in SP30_J['species']][:9]
REG36 = MODREG36.load(); MODLV = []   # R25: remove Mod Map (MurkyCaribic) from player random-mission pool
CORE = '/Game/Shark/Core'; BPD = CORE + '/Blueprints'
SRC = str(_CR_SRC)
SUCC19_TEX = (str(_CR_LV / 'fidelity_ue/succ').replace("\\", "/") + "/")
ENH19_TEX = str(_CR_LV / 'fidelity_ue/enh/tex/enh_')   # ENH19 HUD art (gen_enh_tex.py); T_EnhBubble etc. stay staged
GRAB29_TEX = (str(_CR_LV / 'fidelity_ue/grab29/tex').replace("\\", "/") + "/")   # GRAB29 grab-ambush overlay art (box grab_ambush pack, staged PNGs)
ENH19_CLS = '/Game/Shark/Test29/Fidelity/Enh/BP/BP_EnhTools.BP_EnhTools_C'   # ENH19 staged tools actor (soft: GM CDO class default, IsValidClass guard)   # SUCC19 staged: NEXT button art (gdebrief CLOSE pml relabelled, scr2png)
eal = unreal.EditorAssetLibrary
T = types()
# R30: DLSS 5 removed completely
DLSS5_NR_AVAILABLE = False
DETH19_LINGER = 3.5   # DETH19 + R29: seconds the camera lingers watching the bitten diver fins tumble & sink before the fail debrief appears
def OBJ(c): return BEL.get_object_reference_type(c)
def ARR(t): return BEL.get_array_type(t)
def CP(name): return '%s/%s.%s_C' % (BPD, name, name)
def A(p):
    a = unreal.load_asset(p)
    if a is None: log('MISSING ASSET', p)
    return a
def SND(n): return '%s/Audio/S_%s.S_%s' % (CORE, n, n)
def SND12(n): return '%s/Audio/%s.%s' % (CORE, n, n)
def TEX(sub, n): return '%s/UI/%s/T_%s_%s' % (CORE, sub, sub, n)
KM = '/Script/Engine.KismetMathLibrary'
GS = '/Script/Engine.GameplayStatics'
KS = '/Script/Engine.KismetSystemLibrary'
KStr = '/Script/Engine.KismetStringLibrary'
KA = '/Script/Engine.KismetArrayLibrary'
WD = A(CORE + '/Data/BP_WeaponData').generated_class()
SD = A(CORE + '/Data/BP_SharkData').generated_class()
DD = A(CORE + '/Data/BP_DiverData').generated_class()
WDP = WD.get_path_name(); SDP = SD.get_path_name(); DDP = DD.get_path_name()
if not eal.does_directory_exist(BPD): eal.make_directory(BPD)
# ============ 1. shells: classes + vars + components
GMbp = new_bp(BPD, 'BP_SharkGameMode', unreal.GameModeBase)
Dbp = new_bp(BPD, 'BP_Diver', unreal.Character)
Sbp = new_bp(BPD, 'BP_Shark', unreal.Actor)
Pbp = new_bp(BPD, 'BP_Spear', unreal.Actor)
Bbp = new_bp(BPD, 'BP_ResupplyBoat', unreal.Actor)
Fbp = new_bp(BPD, 'BP_Fish', unreal.Actor)
Hbp = new_bp(BPD, 'BP_SharkHUD', unreal.HUD)
for b in (GMbp, Dbp, Sbp, Pbp, Bbp, Fbp, Hbp): BEL.compile_blueprint(b)
GMc = GMbp.generated_class(); Dc = Dbp.generated_class(); Sc = Sbp.generated_class(); Pc = Pbp.generated_class()
Bc = Bbp.generated_class(); Fc = Fbp.generated_class(); Hc = Hbp.generated_class()
Cbp = new_bp(BPD, 'BP_Critter', unreal.Actor); BLbp = new_bp(BPD, 'BP_Blood', unreal.Actor)
for b in (Cbp, BLbp): BEL.compile_blueprint(b)
Cc = Cbp.generated_class(); BLc = BLbp.generated_class()
FSbp = new_bp(BPD, 'BP_FishSchool', unreal.Actor); BEL.compile_blueprint(FSbp); FSc = FSbp.generated_class()   # fix45 fish
CAbp = new_bp(BPD, 'BP_CareerArea', unreal.Actor); BEL.compile_blueprint(CAbp); CAc = CAbp.generated_class()   # C1 career: secret (bonus_area) / quest_area trigger volume
R, I, B, S, V = T['real'], T['int'], T['bool'], T['string'], T['vector']
def vars_(bp, lst):
    for n, t, d in lst: var(bp, n, t, d)
SVbp = new_bp(BPD, 'BP_SharkSave', unreal.SaveGame)
vars_(SVbp, [('GfxRes', I, '2'), ('GfxWin', I, '0'), ('GfxQual', I, '3'), ('GfxVSync', I, '1'), ('GfxBright', R, '1'), ('GfxWaterBri', R, '1'), ('GfxFOV', R, '80'), ('GfxView', I, '1'), ('GfxVeg', I, '2'), ('GfxAsset', I, '0'), ('GfxFish', I, '1'), ('GfxRTX', I, '0'), ('GfxDLSS', I, '0'), ('GfxFG', I, '0'), ('GfxNR', I, '0'),
             ('Hunts', I, '0'), ('Wins', I, '0'), ('TotalKills', I, '0'), ('LevelBest', ARR(R), ''), ('LevelKills', ARR(I), '')])
vars_(SVbp, [('GameMode', I, '1'), ('EnhTool', I, '0')])
vars_(SVbp, [('SharkRandom', I, '1'), ('SharkMin', I, '2'), ('SharkMax', I, '4'), ('SharkDeny', I, '0'), ('SharkQty31', ARR(I), ''), ('DiffSav31', I, '0'), ('LookSens28', R, '1.0'), ('InvertY28', I, '0'), ('DevMenu34', I, '0')])   # SP30 sharkpick + R28/R31/R34 qty/diff/look/dev-menu toggle
BEL.compile_blueprint(SVbp); SVc = SVbp.generated_class(); SVP = CP('BP_SharkSave')
CSVbp = new_bp(BPD, 'BP_CareerSave', unreal.SaveGame)   # C1 career progress: own SaveGame class + slot (SharkCareer, QA: -SharkCareerSlot=); BP_SharkSave / SharkSave untouched
vars_(CSVbp, [('CareerLvl', I, '0'), ('CareerBon', I, '0')])
BEL.compile_blueprint(CSVbp); CSVc = CSVbp.generated_class(); CSVP = CP('BP_CareerSave')
import divelight_g as DLG   # S25 G: Maglite cookie + PP beam + gun/light sway
import divelight as DL25   # S25 F: dive flashlight + rebindable key; the binding lives in its own SaveGame class + slot 'SharkControls' (never SharkSave)
CTbp = new_bp(BPD, 'BP_ControlsSave', unreal.SaveGame)
vars_(CTbp, [('FlashKey', S, 'F'), ('Ver', I, '1')])
BEL.compile_blueprint(CTbp); CTc = CTbp.generated_class(); CTP = CP('BP_ControlsSave'); DL_DEF = str(DL25.default_index())
DTbp = new_bp(BPD, 'BP_DevTuneSave', unreal.SaveGame)   # CAND75r5: live per-level Dev Studio presets (F8/F9 -> Saved/SaveGames/DevTune_L_<Name>.sav)
vars_(DTbp, [('LevelName', S, ''), ('Vals', ARR(R), '')])
BEL.compile_blueprint(DTbp); DTc = DTbp.generated_class(); DTP = CP('BP_DevTuneSave')
BRbp = new_bp(BPD, 'BP_BugReportSave', unreal.SaveGame)   # CAND75r5: interactive F12 Bug Report + screen circle annotations + typed note!
vars_(BRbp, [('LevelName', S, ''), ('Note', S, ''), ('PlayerLoc', V, ''), ('PlayerRot', T['rotator'], ''), ('DepthFt', R, '0'), ('SpeedCmS', R, '0'), ('SharkCount', I, '0'), ('Vals', ARR(R), ''), ('CircX', ARR(R), ''), ('CircY', ARR(R), ''), ('CircR', ARR(R), '')])
BEL.compile_blueprint(BRbp); BRc = BRbp.generated_class(); BRP = CP('BP_BugReportSave')
vars_(GMbp, [('DevOn', B, 'false'), ('DevPaused', B, 'true'), ('DevTab', I, '0'), ('DevIdx', I, '0'), ('DevReady', B, 'false'), ('DevLvl', S, ''), ('DevToast', S, ''), ('DevToastUntil', R, '0'),
             ('DevGod', B, 'false'), ('DevNoClip', B, 'false'), ('DevSpdMode', I, '0'), ('DevFreeze', B, 'false'), ('DevHideVeg', B, 'false'), ('DevHideBdr', B, 'false'),
             ('DevSpawnSp', I, '7'), ('DevTeeth', B, 'false'), ('DevHideHUD', B, 'false'),
             ('DevVals', ARR(R), ''), ('DevDef', ARR(R), ''), ('DevLvlKeys', ARR(S), ''),
             ('DevPPMats', ARR(OBJ(unreal.MaterialInterface)), ''), ('DevSFMats', ARR(OBJ(unreal.MaterialInterface)), ''), ('DevTopMats', ARR(OBJ(unreal.MaterialInterface)), ''), ('DevScatMats', ARR(OBJ(unreal.MaterialInterface)), ''),
             ('DevPPMid', OBJ(unreal.MaterialInstanceDynamic), ''), ('DevSFMid', OBJ(unreal.MaterialInstanceDynamic), ''), ('DevTopMid', OBJ(unreal.MaterialInstanceDynamic), ''), ('DevScatMid', OBJ(unreal.MaterialInstanceDynamic), ''),
             ('DevSunAct', OBJ(unreal.Actor), ''), ('DevSun', OBJ(unreal.LightComponent), ''), ('DevSky', OBJ(unreal.SkyLightComponent), ''),
             ('DevSav', OBJ(DTc), ''), ('DevBugSav', OBJ(BRc), ''),
             ('DevNames', ARR(S), ''), ('DevMin', ARR(R), ''), ('DevMax', ARR(R), ''), ('DevStep', ARR(R), ''), ('DevNextStep', R, '0'), ('DevMPC', OBJ(unreal.MaterialParameterCollection), ''),
             ('DevBakeVals31', ARR(R), ''), ('DevBakeHas31', ARR(B), ''), ('DevBaked31', B, 'false'), ('DevRstConf31', B, 'false'), ('DevRstT031', R, '-100'),
             ('UserBright', R, '1.0'), ('UserWaterBri', R, '1.0')])
vars_(GMbp, [('Difficulty', R, '1'), ('MatchState', I, '0'), ('Kills', I, '0'), ('KillsRequired', I, '1'), ('SharkCount', I, '0'),
             ('FleeTimeSec', R, '20'), ('AttackTimeSec', R, '40'), ('FleeAt', R, '0'), ('AttackAt', R, '0'), ('WaterSurfaceZ', R, '37.5'), ('SharkSurfMarginCm', R, '250'),
             ('StartInMenu', B, 'true'), ('ScoreTotal', R, '0'), ('DeathReason', I, '0'), ('Success', B, 'false'), ('ResultText', S, ''),
             ('WeaponIndex', I, '2'), ('TankSeconds', R, '480'), ('O2ModSum', R, '0'), ('SpeedModSum', R, '0'),
             ('Weapons', ARR(OBJ(WD)), ''), ('SharkTypes', ARR(OBJ(SD)), ''), ('Diver', OBJ(DD), ''),
             ('MinSharks', I, '2'), ('MaxSharks', I, '4'), ('MapName', S, 'HAWAII WRECK'), ('MapDesc', S, ''),
             ('SpawnFish', B, 'true'), ('FishPerHerd', I, '4'), ('KillLog', S, ''), ('Now', R, '0'), ('TmpLoc', V, ''), ('TmpArr', ARR(OBJ(unreal.Actor)), ''), ('NSpawn', I, '1'), ('FreezeDistCm', R, '1200'), ('LastBiteAt', R, '-100'), ('RiseP', R, '0.75'), ('AtkVarOn', R, '0'), ('SwimV26', R, '0'), ('StalkV28', R, '1'), ('AiV29', R, '1'), ('GrabV29', R, '1')])   # S28c: StalkV28 on by default (QA s28v1: 6/6 rise bites with it on, passes 479-645 cm, natural on sheet)
vars_(GMbp, [('SpRaw', V, ''), ('SpOK', B, 'false'), ('SpA', R, '0'), ('SpR', R, '0'), ('TmpCand', V, '')])   # los52
vars_(GMbp, [('MissP32', R, '0.4'), ('MissR32', R, '2500'), ('MissCD32', R, '10'), ('MissGap32', R, '3'), ('MissHang32', R, '0'), ('MissChgAt', R, '-100')])   # MISS32 miss -> charge (MissP32 0 = off; one roll / nearest eligible)
vars_(GMbp, [('GwGrab35', R, '1'), ('G35BubCls', BEL.get_class_reference_type(unreal.Actor), '')])   # GWGRAB35: heavy-shake grab (1) / LIVE GRAB29 fast shake (0); bubble class (CDO, soft)
vars_(GMbp, [('NoseSteer32', R, '1'), ('YawLeadK', R, '0.25'), ('YawLeadMaxDeg', R, '8')])
vars_(GMbp, [('LookAtkSpd34', R, '1'), ('SpeedQA34', R, '0'), ('BoostThruTurn35', R, '1')])  # FIX35T: keep the look-attack boost through a necessary turn-in (author)  # FIX35: look-attack speed ON by default (HOLD had 0 and nothing set it); QA instrumentation default OFF
vars_(Sbp, [('SpeedEffective34', R, '0'), ('SpeedBase34', R, '0'), ('QAClock34', R, '1000'), ('Seen34', B, 'false'), ('SeenInner34', B, 'false'), ('SeenAcquire34', R, '0'), ('SpeedMul34', R, '1'), ('Ignore34', ARR(OBJ(unreal.Actor)), ''), ('EffortEffective34', R, '0.5'), ('AnimRate34', R, '1'), ('Straight34', B, 'false'), ('Face34', R, '0'), ('Aim35', R, '0'), ('RectMinX34', R, '0'), ('RectMinY34', R, '0'), ('RectW34', R, '0'), ('RectH34', R, '0'), ('ScreenX34', R, '0'), ('ScreenY34', R, '0'), ('MoveBlocked34', B, 'false'), ('Boost35', B, 'false'), ('TurnKeep35', B, 'false')])
vars_(GMbp, [('Glide55', R, '1'), ('Gl55Lo', R, '0.4'), ('Gl55Hi', R, '0.7'), ('Gl55In', R, '2.5'), ('Gl55Out', R, '1.5'), ('Gl55RateK', R, '0.8'), ('Gl55EffK', R, '1.0'), ('Gl55WaveK', R, '1.0'), ('Gl55BoostK', R, '1.0'), ('Gl55LoMeg', R, '0.75'), ('Gl55HiMeg', R, '0.95')])   # GLIDE55: tail glides through tight turns (author)
vars_(Sbp, [('Gl55', R, '0')])   # GLIDE55 smoothed tight-turn glide factor 0..1
vars_(GMbp, [('Twist58', R, '1'), ('Tw58Sus', R, '0.25'), ('Tw58Hold', R, '0.6'), ('Tw58Rel', R, '4.0'), ('Tw58Lead', R, '1.0'), ('Tw58InS', R, '12.0'), ('Tw58OutS', R, '6.0'), ('Tw58Min', R, '8.0'), ('Tw58Glide', R, '1.0')])   # TWIST58: turn bend only at turn-in, then back to the normal swim (author)
vars_(Sbp, [('Tw58Ref', R, '0'), ('Tw58T', R, '0'), ('Tw58I', R, '1'), ('Tw58E', R, '1')])   # TWIST58 envelope state
vars_(Sbp, [('MZt60', R, '0'), ('MZo60', R, '0')])   # MENU60 menu-shark height offset target / eased
vars_(Sbp, [('MClr71', R, '0'), ('MRdy71', B, 'false'), ('MPh71', R, '0'), ('MHid71', B, 'true'), ('MAll71', B, 'false'), ('MDir71', R, '1'), ('MPk71', R, '0'), ('MDt71', R, '900'), ('MDo71', R, '900')])   # MENU71 clear-frame count / revealed / pass phase / hidden / all tiers blocked / crossing side / parked frames
vars_(GMbp, [('Spine54', R, '1'), ('Sp54YawK', R, '1.08'), ('Sp54PitchK', R, '1.0'), ('Sp54SegMaxY', R, '17'), ('Sp54SegMaxP', R, '9'), ('Sp54Rate', R, '0.88'), ('Sp54RateP', R, '1.08'), ('Sp54BSX', R, '0.45'), ('Sp54HeadK', R, '0.32'), ('Sp54HeadMaxY', R, '12'), ('Sp54HeadMaxP', R, '14'), ('Sp54SgnY', R, '1'), ('Sp54SgnP', R, '-1'), ('Sp54Bank', R, '0.72'), ('Sp54ForceY', R, '0'), ('Sp54ForceP', R, '0'), ('Sp54WaveA', R, '11.8'), ('Sp54WaveHz', R, '1.18'), ('Sp54WaveK', R, '0.88'), ('Sp54WaveRef', R, '26'), ('Sp54WaveP', R, '0.22'), ('Sp54WaveRefP', R, '6'), ('Sp54ApK', R, '0.82'), ('Sp54HeadW', R, '1.05'), ('Sp54HeadB', R, '1.02'), ('Sp54HeadM', R, '1.18'), ('Sp54RearW', R, '1.08'), ('Sp54RearB', R, '1.12'), ('Sp54RearM', R, '1.58'), ('Sp54SizeRef', R, '160'), ('Sp54SizeMin', R, '0.26'), ('Sp54RatePW', R, '1'), ('Sp54RatePB', R, '1'), ('Sp54RatePM', R, '1'), ('Sp54WaveAW', R, '1.05'), ('Sp54WaveAB', R, '1.08'), ('Sp54WaveAM', R, '1.18'), ('Sp54WaveYRef', R, '1'), ('Sp54ArcY', R, '1.08'), ('Sp54BanKP', R, '0.48'), ('Sp54BanN', R, '0.38'), ('Sp54WaveT', R, '3'), ('Sp54WaveSus', R, '0.38'), ('Sp54JMaxY', R, '18'), ('Sp54JMaxP', R, '9'), ('Sp54PArcW', R, '0.68'), ('Sp54PArcB', R, '1.22'), ('Sp54PArcM', R, '1.18'), ('Sp54PArcT', R, '0.88'), ('Sp54PArcG', R, '0.88')])   # CAND75r6 SPINE54: crisp predatory caudal power + smooth banking & head lead
vars_(GMbp, [('BoatWaveOn75', R, '1'), ('WaveAmp75', R, '28'), ('WaveLen75', R, '1400'), ('WaveSpd75', R, '0.85'), ('BoatActors75', ARR(OBJ(unreal.Actor)), ''), ('BoatBaseLoc75', ARR(V), ''), ('BoatBaseRot75', ARR(T['rotator']), ''), ('MegSpawned75', B, 'false'), ('PickSp75', OBJ(SD), ''), ('AltFound75', B, 'false'), ('SpawnedCnt75', I, '0'), ('BestSpLoc27', V, ''), ('BestSpD27', R, '0')])   # CAND75r2/r3 + R27 spawn distance guard
vars_(GMbp, [('BloodLoc75', V, ''), ('BloodTime75', R, '-100'), ('StrikeLoc75', V, ''), ('StrikeTime75', R, '-100'), ('EcoCnt75', I, '0'), ('AmbNext75', R, '14.0'), ('AmbKind75', I, '0'), ('HasWhale75', B, 'false'), ('WhaleNext75', R, '35.0'), ('Whales32', ARR(OBJ(unreal.Actor)), '')])   # CAND75r8/r9/R20/R32 whale avoidance cache
vars_(GMbp, [('GWSpd43', R, '1'), ('GW43RangeCm', R, '1150'), ('GW43BurstK', R, '2.15'), ('GW43Accel', R, '2.4'), ('GW43ChargeRateCap', R, '3.0')])   # R24 #07: smooth muscular 0.6-0.9s attack surge (zero sudden velocity warp!)
vars_(GMbp, [('JawsProb19', R, '0.42'), ('JawsCD19', R, '45.0'), ('LastJawsAt19', R, '-100')])   # R19: Deep-water Great White probabilistic vertical surface ambush
vars_(GMbp, [('SpearFloat38', R, '1'), ('SpearStickK38', R, '0.16')])   # SPEARFLOAT38 + R27 #42: tight skin-flush bone embed (zero floating spears!)
vars_(GMbp, [('DeadSink41', R, '1'), ('DeadSinkCmS', R, '18'), ('DeadRollSec', R, '20.0'), ('DeadSettleOffCm', R, '25'), ('DeadDriftCmS', R, '8')])   # DEADSINK41: 0=legacy unswept sink; 1=belly-up roll + traced settle
vars_(Sbp, [('DS8LimpActive', B, 'false'), ('DS41Settled', B, 'false'), ('DS41HitZ', R, '0'), ('DS41StartZ', R, '0'), ('DS41Roll0', R, '0'), ('DS41Pitch0', R, '0'), ('DS41Yaw0', R, '0')])   # DEADSINK41 settle latch
vars_(GMbp, [('CareerIdx', I, '-1'), ('QuestDone', B, 'false'), ('BonusFound', B, 'false')])   # C1 career: mission index (?career=N), quest_area reached, secret found this run
vars_(GMbp, [('OpenRoam36', R, '1'), ('OpenRoamSec', R, '30'), ('OpenRoamUntil', R, '0'), ('OpenRoamCancelCm', R, '850'), ('KnifeNoFlee36', R, '1'), ('SmallStalk36', R, '1'), ('PreferOrigSpawn36', R, '0')])   # R23 #24: far initial spawn + 30s opening calm before closing in!
vars_(GMbp, [('NoRetreat71', R, '1'), ('WTier71', ARR(I), '')])   # NR71 (author): 1 = tier gate for the hit->retreat reaction on; WTier71 = tier of Weapons[i] (column of the WEAPONS grid, knife 0)
vars_(GMbp, [('Dying', B, 'false')])
vars_(GMbp, [('EnhOn', B, 'true'), ('EnhLine', S, ''), ('EnhFX', R, '0'), ('EnhTool', I, '0'), ('EnhTools', OBJ(unreal.Actor), ''), ('EnhClass', BEL.get_class_reference_type(unreal.Actor), '')])   # ENH19 Enhanced game mode   # DETH19: diver died, death-camera linger running (EndMission win is ignored from then on; pause menu blocked)
vars_(GMbp, [('EnhLit', B, 'true')])   # ENH19b: air-bladder wash lit (false = dark level with the flashlight off)
vars_(CAbp, [('Kind', I, '0'), ('Ext', V, '')])   # C1 career: 0 secret / 1 quest, box half extent (cm)
BEL.compile_blueprint(CAbp)   # C1: GM StartHunt sets Kind/Ext on the spawned area, so the class must carry them before the GM graph is built
vars_(Sbp, [('LosOK', B, 'true'), ('LosT', R, '0'), ('BlockT', R, '0'), ('Crumbs', ARR(V), ''), ('CrumbI', I, '0'), ('CrumbT', R, '0'), ('DetFound', B, 'false'), ('DetOn', B, 'false'), ('DetGoal', V, ''), ('RepOK', B, 'false'), ('RepA', R, '0'), ('RepR', R, '0'), ('TmpCand', V, ''), ('LogLosT', R, '0')])   # los52
vars_(Sbp, [('MissAt', R, '-100'), ('MissSeen', R, '-100'), ('MissLoc', V, ''), ('MissT32', R, '-100')])   # MISS32
vars_(Dbp, [('Health', R, '100'), ('O2', R, '480'), ('O2Max', R, '480'), ('Ammo', I, '6'), ('WState', I, '0'), ('WTimer', R, '0'),
            ('W', OBJ(WD), ''), ('Dead', B, 'false'), ('AtSurface', B, 'false'), ('CamAbove', B, 'false'), ('PrevAbove', B, 'false'), ('SurfT0', R, '-100'), ('DiveT0', R, '-100'), ('PrevYaw', R, '0'), ('TurnS', R, '0'), ('FlashA', R, '0'),
            ('FlashT', R, '0'), ('FlashDur', R, '1'), ('BreathNext', R, '0'), ('HeartNext', R, '0'), ('NearestDist', R, '100000'),
            ('Bob', R, '0'), ('BobDir', R, '1'), ('MsgText', S, ''), ('MsgUntil', R, '0'), ('DepthFt', R, '0'), ('Heading', R, '0'),
            ('LMBPrev', B, 'false'), ('SwimSpeed', R, '150'), ('GM', OBJ(GMc), ''), ('Now', R, '0'), ('Dt', R, '0'),
            ('WaterZ', R, '37.5'), ('EyeHeight', R, '31'), ('HeadAboveCm', R, '52'), ('SurfaceDepthCm', R, '30'), ('Moving', B, 'false'),
            ('SpottedShark', OBJ(Sc), ''), ('LastSuffocate', R, '0'), ('MPC', OBJ(unreal.MaterialParameterCollection), ''),
            ('MouseSens', R, '1.0'), ('InvertY28', B, 'false'), ('DepthMul', R, '1'), ('Fwd', R, '0'), ('Rgt', R, '0'), ('Upv', R, '0'), ('EyeZ', R, '0'), ('BestD', R, '0'), ('CausLvl', ARR(S), ''), ('CausMI', ARR(OBJ(unreal.MaterialInterface)), ''), ('CausI', I, '-1'), ('CausMID', OBJ(unreal.MaterialInstanceDynamic), ''), ('LampLvl', ARR(S), ''), ('LampI', I, '-1')])
vars_(Dbp, [('LightOn', B, 'false'), ('FlashIdx', I, DL_DEF), ('KeyNames', ARR(S), ''), ('CtlSav', OBJ(CTc), '')])   # S25 F
vars_(Dbp, [('SimLMB', B, 'false')])   # UIC31 QA hook: held 'left mouse' for the menu click-through smoke
vars_(Dbp, DLG.vars_list(R, B, OBJ))   # S25 G sway + light MPC
vars_(Dbp, [('DeadAt', R, '-100'), ('EndSent', B, 'false'), ('DeathR', I, '0')])   # DETH19 death-camera linger: time of death, fail EndMission sent, death reason
vars_(Sbp, [('BendL', R, '0'), ('JawL', R, '0')])   # S28g MV fix
vars_(Sbp, [('Grab29', B, 'false'), ('GrabMeg', B, 'false'), ('GrabOn', B, 'false'), ('GrabT0', R, '-100'), ('GrabHits', R, '0'), ('GrabBM', R, '1')])   # GRAB29 shark: eligible (white/meg), meg, holding, hold start, hits, BiteMult at the grab
vars_(Sbp, [('G35W', R, '0'), ('G35S', R, '0'), ('G35S2', R, '0'), ('G35S3', R, '0'), ('GBub35', R, '0')])   # GWGRAB35 shark: gate x holding, shake waveform (head / roll / tail lags), bubble bursts fired
vars_(Sbp, [('G35Bubs', ARR(OBJ(unreal.Actor)), '')])   # ART35 fix2: grab bubbles spawned this hold (killed at the water surface)
vars_(Sbp, [('MegAI', B, 'false'), ('MegHoldT', R, '0'), ('MegGoalT', R, '0'), ('MegPick', B, 'false'), ('MegGoal', V, ''), ('MegCand', V, ''), ('MegBestD', R, '0'), ('MegA', R, '0'), ('MegR', R, '0')])   # MEG30 open-water Meg AI
vars_(Sbp, [('RetTier71', R, '0')])   # NR71: hits from weapons with tier < RetTier71 = flinch only, no retreat (0 = always retreat as before)
vars_(Dbp, [('Grabbed', B, 'false'), ('GrabT0', R, '-100'), ('GrabHitT', R, '-100'), ('GrabMeg', B, 'false'), ('G29OY', R, '0'), ('G29OP', R, '0'),
            ('GrabShark', OBJ(unreal.Actor), ''), ('G30Cam', R, '0'), ('G30Hid', B, 'false'), ('G30Act', B, 'false'), ('G30HL', R, '160'), ('G30Head', V, ''), ('G30F', V, ''), ('G30R', V, ''), ('G30U', V, '')])   # GRAB30 grab camera   # GRAB29 diver: held, start, last hit, meg face, camera-shake offsets
vars_(Dbp, [('G35Q', R, '0'), ('GrabStrug', R, '0'), ('SpcPrev', B, 'false'), ('Recoil75', R, '0'), ('EnhOn', B, 'false'), ('LowHPNext75', R, '0'), ('TorchFlickerUntil12', R, '-100'), ('SurfWindNext12', R, '0'),
            ('JawsFocus', B, 'false'), ('JawsFocusShark', OBJ(unreal.Actor), ''), ('JawsFocusT0', R, '-100'), ('JawsFocusCam', R, '0'), ('JawsFocusHead', V, ''), ('JawsFocusAct', B, 'false'),
            ('KnifeOn27', B, 'false'), ('SavedWIdx27', I, '3'), ('SavedAmmo27', I, '6'), ('SavedWState34', I, '0'), ('SavedWTimer34', R, '0'), ('BaseFov34', R, '80.0'), ('L3Boost27', B, 'false'), ('GPYPrev27', B, 'false'), ('GPXPrev27', B, 'false'), ('GPAPrev27', B, 'false'), ('DPUPrev27', B, 'false'), ('DPLPrev27', B, 'false'), ('DPRPrev27', B, 'false'), ('DPDPrev27', B, 'false'), ('GPRSPrev30', B, 'false'), ('RMBPrev31', B, 'false'), ('SpearHidePrev31', R, '-1.0'), ('LTZoom27', R, '0')])   # CAND75 + R19 + R27..R34 Xbox controller, grab counter, FOV zoom & weapon state
vars_(Sbp, [('SubThumpCD75', R, '-100'), ('WoundBloodUntil75', R, '-100'), ('WoundBloodNext75', R, '-100'), ('WhooshCD12', R, '-100'), ('FloorAtk27', R, '0')])   # CAND75r8/r12 + R27 floor attack relaxation
vars_(Sbp, [('AnimEnable', R, '0'), ('SpeedNorm', R, '0.5'), ('TurnRateNorm', R, '0'), ('TurnTightness', R, '0'), ('PitchCurv', R, '0'), ('ThrustEffort', R, '0.5'), ('FlinchAmt', R, '0'), ('AmbushState', I, '0'),
            ('HeadSteerYaw', R, '0'), ('HeadSteerPitch', R, '0'), ('SwimThrust', R, '0.5'),
            ('HitSeverity', R, '0'), ('PanicAmt', R, '0'),
            ('IsSmall', B, 'false'), ('IsLarge', B, 'false'), ('IsWhite', B, 'false'), ('FlinchAmp', R, '0.6'), ('TailFreqHz', R, '0.5'),
            ('JawsLvlOK', B, 'false'), ('JawsAmbush', B, 'false'), ('JawsCamFired', B, 'false'), ('JawsCheckT', R, '0'),
            ('CloseAtkT24', R, '0'), ('TunnelTight24', R, '0'), ('PrevSpd24', R, '240'), ('AccelNorm24', R, '0'), ('SpdMulS24', R, '1'), ('MenuPh24', R, '0'),
            ('WAvoidYaw32', R, '0'), ('WAvoidPit32', R, '0'), ('WAvoidPush32', V, ''),
            ('StuckRefLoc35', V, ''), ('StuckRefT35', R, '0'), ('StuckEscUntil35', R, '-100'), ('StuckCnt35', I, '0'), ('StuckBestD35', R, '0'), ('StuckEscGoal35', V, ''),
            ('Fakeout39', B, 'false'), ('MissStreak39', I, '0'), ('FakeSide39', R, '1')])   # R19..R39: procedural AnimBP + 15ft cushion + whale avoidance + stuck escape + committed strike homing & fakeout cap
vars_(Sbp, [('Species', OBJ(SD), ''), ('HP', R, '75'), ('HPMax', R, '75'), ('Speed', R, '200'), ('YawRate', R, '60'), ('PitchRate', R, '30'), ('YawVel', R, '0'), ('PitchVel', R, '0'), ('StalkDir', R, '1'), ('BendS', R, '0'), ('BankDeg', R, '0'), ('AvoidR', R, '300'), ('AvoidStr', R, '0'), ('AvoidBias', R, '0'), ('AvoidPitch', R, '0'), ('AtkT0', R, '-100'), ('PrevBeh', I, '3'), ('BiteT0', R, '-100'), ('HitT0', R, '-100'), ('SpdS', R, '1'), ('JawS', R, '0'), ('AwayUntil', R, '-100'), ('AwayGoal', V, ''), ('CloseT', R, '0'), ('LogSpdT', R, '0'),
            ('Behaviour', I, '3'), ('NextDecide', R, '0'), ('Goal', V, ''), ('NextRetarget', R, '0'), ('PatrolUntil', R, '0'),
            ('FleeUntil', R, '0'), ('Dead', B, 'false'), ('Fear', R, '0'), ('BiteCD', R, '0'), ('Score', R, '0'), ('ScaleK', R, '1'), ('ColPushN', R, '0'), ('BiteGap', R, '999'), ('BiteD', R, '-999'), ('BiteN', R, '0'), ('FlinchT0', R, '-100'), ('FlinchSgn', R, '1'), ('RateS', R, '1'), ('HitN', R, '0'), ('FleeDistS', R, '3000'), ('FleeSide', R, '1'), ('FleeT0', R, '-100'), ('RoamUntil', R, '0'), ('StalkUntil', R, '0'), ('ApprMode', I, '0'), ('ApprPick', B, 'false'), ('ApprSide', R, '1'), ('ApprT0', R, '0'), ('ApprGoal', V, ''), ('CoverPt', V, ''), ('CovOK', B, 'false'), ('CovA', R, '0'), ('StrikeT0', R, '-100'), ('MinD', R, '99999'), ('Bold', R, '0.6'), ('FleeK', R, '1'), ('RoamK', R, '1'), ('StalkK', R, '1'), ('StalkRadK', R, '1'), ('DisengageK', R, '1'), ('PBelow', R, '0.3'), ('PCover', R, '0.3'), ('RiseK', R, '0'), ('RiseOn', B, 'false'), ('RiseHold', R, '0'), ('UTurnT0', R, '-100'), ('UTurnSgn', R, '1'), ('AvoidC', R, '99999'), ('Desp', B, 'false'), ('AmbHold', R, '0'), ('RiseEnd', R, '-100'), ('FloorZ26', R, '-99999'), ('AtkVar', I, '0'), ('FleeAll', B, 'false'), ('CamFwd', V, ''), ('CamLoc', V, ''), ('ViewDot', R, '0'), ('Rnd', R, '0'), ('BoneBend', B, 'false'), ('Effort', R, '0.5'), ('PitchLead', R, '0'), ('YawLead', R, '0'), ('TmpV20', V, ''), ('InspT', R, '-100'), ('LungeT0', R, '-100'), ('LungeSgn', R, '1'), ('OneShotEnd', R, '-100'), ('OSk', R, '0'), ('SB30', R, '0'),   # STEP20 / AI30 side bite flag
            ('DotStart', ARR(R), ''), ('DotEnd', ARR(R), ''), ('DotRate', ARR(R), ''), ('Home', V, ''), ('GM', OBJ(GMc), ''),
            ('DiverRef', OBJ(Dc), ''), ('Now', R, '0'), ('Dt', R, '0'), ('Dist', R, '0'), ('HalfLen', R, '164'), ('BiteDamage', R, '40'),
            ('AttackDist', R, '1500'), ('DeadTime', R, '0'), ('LoggedAtk', B, 'false'), ('KillText', S, '')])
vars_(Pbp, [('StickLoc', V, ''), ('Vel', V, ''), ('Origin', V, ''), ('Range', R, '1500'), ('Direct', R, '10'), ('DotRateV', R, '0'), ('DotLen', R, '0'),
            ('DotDelay', R, '0'), ('Falloff', B, 'false'), ('Zones', B, 'true'), ('Stuck', B, 'false'), ('Life', R, '0'), ('Sink', B, 'false'), ('Floor', B, 'false'),
            ('ImpactSnd', OBJ(unreal.SoundBase), ''), ('ShooterRef', OBJ(unreal.Actor), ''), ('FM', R, '1'), ('Dt', R, '0'), ('NewLoc', V, '')])
vars_(Pbp, [('Host', OBJ(Sc), ''), ('HMesh', OBJ(unreal.SkeletalMeshComponent), ''), ('HMID', OBJ(unreal.MaterialInstanceDynamic), ''), ('Bone', T['name'], ''), ('BRelT', BEL.get_struct_type(unreal.Transform.static_struct()), ''), ('BBx', R, '0'), ('BBy', R, '0'), ('BBz', R, '0'), ('BBw', R, '0'), ('BOn', B, 'false')])   # s15 bend: spear follows the shark's BENDARC bend
vars_(Pbp, [('Dbg', I, '0'), ('BK', R, '0')])
vars_(Pbp, [('MissSent', B, 'false'), ('BestD32', R, '100000'), ('BestSh32', OBJ(unreal.Actor), ''), ('Rnd32', R, '0')])   # MISS32   # s15b debug: hit-chain stage + last bend read
vars_(Pbp, [('SF38', R, '0'), ('T13tmp', BEL.get_struct_type(unreal.Transform.static_struct()), ''), ('BubNext75', R, '0'), ('BestBone32', T['name'], 'None'), ('BestBD32', R, '100000'), ('BestBLoc32', V, '')])   # SPEARFLOAT38 + R32 animated spine attach
vars_(Bbp, [('OxygenAdd', R, '300'), ('AmmoAdd', I, '9999'), ('HitpointsAdd', R, '0'), ('UseText', S, 'RESUPPLIED: AIR, AMMO & TOOLS'), ('NextUse', R, '0'), ('Used', B, 'false'), ('BoatRadXY29', R, '540'), ('WaterZ29', R, '0'), ('NextChk29', R, '0')])   # C2 career + R25..R32 (00308: NEVER heal HP!)
vars_(Cbp, [('Kind', I, '0'), ('SizeMul', R, '1'), ('Glow', R, '0'), ('Home', V, ''), ('Goal', V, ''), ('Spd', R, '50'), ('NextGoal', R, '0'), ('Now', R, '0'), ('Dt', R, '0'), ('Flee', R, '0'), ('Turn', R, '35'), ('ShD', R, '1000000'), ('YawVelC', R, '0'), ('BankC', R, '0'), ('AvoidYawC', R, '0'), ('AvoidPitchC', R, '0'), ('AvoidStrC', R, '0'), ('WaterZC', R, '0')])   # s20+R23+R24+R25: damped turns, banking, terrain avoidance & underwater ceiling
vars_(FSbp, [('Species', I, '1'), ('Count', I, '8'), ('Tier', I, '1'), ('Radius', R, '250'), ('ZLo', R, '0'), ('ZHi', R, '100'), ('Spawned', B, 'false'), ('Members', ARR(OBJ(unreal.Actor)), ''), ('Home', V, ''), ('Goal', V, ''), ('NextGoal', R, '0'), ('SwimR', R, '900'), ('SwimSpd', R, '26'), ('SizeMul', R, '1'), ('Glow', R, '0'), ('WaterZFS', R, '0')])   # fix45 fish + R25 underwater ceiling
vars_(BLbp, [('T0', R, '0'), ('Big', R, '1'), ('Now', R, '0')])
for b in (Cbp, BLbp): BEL.compile_blueprint(b)
vars_(Fbp, [('Species', I, '0'), ('TintI', I, '0'), ('School', OBJ(unreal.Actor), ''), ('Offs', V, ''), ('Home', V, ''), ('Goal', V, ''), ('SpeedCmS', R, '15'), ('TurnRate', R, '135'), ('Radius', R, '600'), ('FleeDist', R, '300'),
            ('NextGoal', R, '0'), ('Now', R, '0'), ('EcoKind', I, '0'), ('PatrolR', R, '600'), ('TurnSpd75', R, '1.15'), ('GMRef75', OBJ(GMc), ''), ('ShSc75', B, 'false'),
            ('YawVelF', R, '0'), ('PitchVelF', R, '0'), ('BankF', R, '0'), ('FishBendF', R, '0'), ('MaxYawF', R, '38'), ('AvoidYawF', R, '0'), ('AvoidPitchF', R, '0'), ('AvoidStrF', R, '0'), ('WaterZF', R, '0'),
            ('TickN27', I, '0'), ('WallHit27', B, 'false'), ('WallDist27', R, '9999'), ('WallNorm27', V, '')])   # R23..R27: smooth wide fish turns, ceiling & staggered FPS optimization
vars_(Hbp, [('Screen', I, '0'), ('SX', R, '1'), ('SY', R, '1'), ('MX', R, '0'), ('MY', R, '0'), ('Click', B, 'false'), ('LMBPrev', B, 'false'), ('SimMX', R, '0'), ('SimMY', R, '0'), ('SimClick', B, 'false'), ('BtnScr', I, '0'),
            ('EscPrev', B, 'false'), ('PPrev', B, 'false'), ('GM', OBJ(GMc), ''), ('DiverRef', OBJ(Dc), ''), ('Now', R, '0'), ('HudEnhOn', B, 'true'),
            ('BtnScreen', ARR(I), ''), ('BtnId', ARR(I), ''), ('BtnBox', ARR(T['vector']), ''), ('BtnBox2', ARR(T['vector']), ''),
            ('BtnArea', ARR(T['vector']), ''), ('BtnArea2', ARR(T['vector']), ''),
            ('BtnTexN', ARR(OBJ(unreal.Texture2D)), ''), ('BtnTexS', ARR(OBJ(unreal.Texture2D)), ''), ('BtnTexP', ARR(OBJ(unreal.Texture2D)), ''),
            ('ScreenBG', ARR(OBJ(unreal.Texture2D)), ''), ('GlyphU', ARR(R), ''), ('GlyphV', ARR(R), ''), ('GlyphW', ARR(R), ''), ('GlyphH', ARR(R), ''),
            ('FontTex', ARR(OBJ(unreal.Texture2D)), ''), ('FontH', ARR(R), ''), ('Tex', ARR(OBJ(unreal.Texture2D)), ''),
            ('MenuMsg', S, ''), ('MenuMsgUntil', R, '0'), ('Hover', I, '-1'), ('LightBlink', R, '0'), ('SetTab', I, '0'), ('GfxRes', I, '2'), ('GfxWin', I, '0'), ('GfxQual', I, '3'), ('GfxVSync', I, '1'), ('GfxBright', R, '1.0'), ('GfxWaterBri', R, '1.0'), ('SetDragI', I, '-1'), ('GfxFOV', R, '80.0'), ('GfxView', I, '1'), ('GfxVeg', I, '2'), ('GfxAsset', I, '0'), ('GfxFish', I, '1'), ('GfxRTX', I, '0'), ('GfxDLSS', I, '0'), ('GfxFG', I, '0'), ('GfxNR', I, '0')])
vars_(GMbp, [('SpPool', ARR(OBJ(SD)), ''), ('SpFirst', ARR(I), ''), ('SpCnt', ARR(I), ''), ('SpMapKeys', ARR(S), ''), ('SpMapAllow', ARR(I), ''), ('SpBaseAllow', I, '0'), ('SpAllowIdx', ARR(I), ''), ('SpPinTypes31', ARR(OBJ(SD)), ''), ('SpS', I, '0'), ('SpEff', I, '0'), ('SpRandom', B, 'false')])   # SP30 + R31 sharkpick & per-species pinned qty
var(GMbp, 'ModSharkPool', ARR(OBJ(SD)), ''); var(GMbp, 'ModFogMats', ARR(OBJ(unreal.MaterialInterface)), ''); var(GMbp, 'ModMID', OBJ(unreal.MaterialInstanceDynamic), '')   # fix36 mods
# C1 career: mission table (core_build/src/career.json, baked into the HUD CDO below), progress (BP_CareerSave), mission screen / equip flow
vars_(Hbp, [('CarSel', I, '-1'), ('CarPick', I, '0'), ('CarLvl', I, '0'), ('CarBon', I, '0'), ('CarClr', R, '-100'), ('CarSlot', S, 'SharkCareer'), ('CSav', OBJ(CSVc), ''),
            ('CarMap', ARR(I), ''), ('CarKills', ARR(I), ''), ('CarBoxC', ARR(V), ''), ('CarBoxE', ARR(V), ''), ('CarBonM', ARR(I), ''),
            ('CarTitle', ARR(S), ''), ('CarDesc', ARR(S), ''), ('CarObj', ARR(S), ''), ('CarSucc', ARR(S), ''), ('CarBonT', ARR(S), ''), ('CarAch', ARR(S), ''),
            ('CarIcon', ARR(OBJ(unreal.Texture2D)), ''), ('CarRwd', ARR(OBJ(unreal.Texture2D)), ''), ('CarBIc', ARR(OBJ(unreal.Texture2D)), ''), ('StampTex', OBJ(unreal.Texture2D), ''),
            ('EqCar', ARR(I), ''), ('EqBonM', ARR(I), ''), ('EqFixD', B, 'false'), ('AchY', R, '0')])
vars_(Hbp, [('DebriefBonIdx', I, '-1'), ('DebriefCS', B, 'false'), ('CarNextChk', B, 'false')])   # SUCC19 success stack: first bonus line, career-success flag, menu ?carnext check done
vars_(Hbp, [('FlashIdx', I, DL_DEF), ('BindWait', B, 'false'), ('KeyNames', ARR(S), ''), ('KeyLbl', ARR(S), ''), ('CtlSav', OBJ(CTc), '')])   # S25 F
# components
try:
    cam = comp(Dbp, unreal.CameraComponent, 'Cam')
    cam.set_editor_property('relative_location', unreal.Vector(0, 0, 31)); cam.set_editor_property('use_pawn_control_rotation', True)   # STEP14: eye 24 cm below the 55 cm capsule top (was 64 / 88)
    cam.set_editor_property('field_of_view', 80.0)
    gun = comp(Dbp, unreal.StaticMeshComponent, 'GunMesh', 'Cam')
    # weapon GLBs are modelled in cm along +Z (muzzle/tip at +Z); the import turned that into +Y x100: undo both
    # first-person view model, lower right like the original (ui.def scr_pos/scr_scale: the gun is drawn reduced in front of the eye)
    gun.set_editor_property('relative_location', unreal.Vector(16, 10, -10))
    gun.set_editor_property('relative_rotation', unreal.Rotator(roll=0, pitch=1.5, yaw=-92))
    gun.set_editor_property('relative_scale3d', unreal.Vector(0.0045, 0.0045, 0.0045))
    gun.set_collision_enabled(unreal.CollisionEnabled.NO_COLLISION)
    import headlamp; headlamp.component(Dbp, comp, log)   # step5: shared head lamp (profile global.headlamp), off by default
    try: DL25.component(Dbp, comp, log)   # S25 F: DiveLight spot + DiveBeam scatter cone, both off at spawn
    except Exception: log('DIVELIGHT FAIL', traceback.format_exc())
    try: DLG.assets(log); DLG.component(Dbp, comp, cam, log)   # S25 G
    except Exception: log('DIVELIGHT G FAIL', traceback.format_exc())
    gun.set_editor_property('cast_shadow', False)
    try:
        _sds15 = unreal.get_engine_subsystem(unreal.SubobjectDataSubsystem)
        _hs15 = _sds15.k2_gather_subobject_data_for_blueprint(Sbp)
        _root15 = _hs15[0] if _hs15 else None
        _del15 = []
        for _h15 in _hs15:
            _o15 = unreal.SubobjectDataBlueprintFunctionLibrary.get_object(_sds15.k2_find_subobject_data_from_handle(_h15))
            if _o15 and 'EyeShine' in _o15.get_name(): _del15.append(_h15)
        if _del15 and _root15 is not None:
            _sds15.delete_subobjects(_root15, _del15, Sbp)
            log('R15 removed EyeShine subobjects:', len(_del15))
    except Exception as _e15: log('R15 EyeShine cleanup', _e15)
    box = comp(Sbp, unreal.BoxComponent, 'Body')
    box.set_editor_property('box_extent', unreal.Vector(164, 56, 36))
    box.set_collision_profile_name('BlockAllDynamic')
    box.set_collision_response_to_channel(unreal.CollisionChannel.ECC_PAWN, unreal.CollisionResponseType.ECR_IGNORE)   # PM28 col: diver contact = col28 push (shark tick)
    mesh = comp(Sbp, unreal.SkeletalMeshComponent, 'Mesh', 'Body')
    mesh.set_editor_property('ld_max_draw_distance', 0.0)   # POPIN34: disable shark distance cull (was fix30 2800; Mystery/Mega pop)
    mesh.set_editor_property('bounds_scale', 2.0)   # POPIN34: enlarge bounds for swim/WPO so frustum does not eat bent mesh
    skm = A('/Game/Shark/Characters/SK_BlueShark/SK_BlueShark/SkeletalMeshes/SK_BlueShark')
    mesh.set_editor_property('skeletal_mesh_asset', skm) if hasattr(mesh, 'set_skeletal_mesh_asset') or True else None
    an = A('/Game/Shark/Characters/SK_BlueShark/SK_BlueShark/SkeletalMeshes/SK_BlueShark_Anim')
    mesh.set_editor_property('animation_mode', unreal.AnimationMode.ANIMATION_SINGLE_NODE)
    try:
        ad = mesh.get_editor_property('animation_data'); ad.set_editor_property('anim_to_play', an); ad.set_editor_property('saved_looping', True); ad.set_editor_property('saved_playing', True)
        mesh.set_editor_property('animation_data', ad)
    except Exception as e: log('anim data', e)
    mesh.set_collision_enabled(unreal.CollisionEnabled.NO_COLLISION)
    # SK_BlueShark is modelled along +Y (nose +Y, pivot 73.6 cm behind centre): turn it to face +X and centre it in the body box
    mesh.set_editor_property('relative_rotation', unreal.Rotator(0, 0, -90) if False else unreal.Rotator(roll=0, pitch=0, yaw=-90))
    mesh.set_editor_property('relative_location', unreal.Vector(73.6, 0.8, 4.8))
    try:
        bb = skm.get_bounds(); log('shark bounds', bb.box_extent, bb.origin)
    except Exception as e: log('bounds', e)
    pm = comp(Pbp, unreal.StaticMeshComponent, 'Mesh')
    pm.set_collision_enabled(unreal.CollisionEnabled.NO_COLLISION)
    pm.set_editor_property('static_mesh', A(CORE + '/Weapons/SM_W_spear_spear/spear/StaticMeshes/spear'))
    # original spear.pmd: 42 cm shaft, head at +Z (GLB) = +Y x100 after import -> scale 0.01, yaw -90 (tip forward), tip on the actor origin
    pm.set_editor_property('relative_rotation', unreal.Rotator(roll=0, pitch=0, yaw=-90))
    pm.set_editor_property('relative_scale3d', unreal.Vector(0.01, 0.01, 0.01))
    pm.set_editor_property('relative_location', unreal.Vector(-7.65, 0.45, -0.19))
    bx = comp(Bbp, unreal.BoxComponent, 'Trigger')
    bx.set_editor_property('box_extent', unreal.Vector(280, 220, 130))
    bx.set_collision_profile_name('OverlapAllDynamic')
    bm = comp(Bbp, unreal.StaticMeshComponent, 'BoatMesh', 'Trigger')
    bm.set_editor_property('static_mesh', A('/Game/Shark/Props/SM_SimpleBoat/SM_SimpleBoat/StaticMeshes/SM_SimpleBoat'))
    bm.set_editor_property('visible', False)
    comp(FSbp, unreal.SceneComponent, 'Root')   # fix45 fish: school marker transform
    ca_ = comp(CAbp, unreal.BoxComponent, 'Area'); ca_.set_collision_profile_name('OverlapAllDynamic'); ca_.set_editor_property('box_extent', unreal.Vector(100, 100, 100))   # C1 career (invisible trigger)
    fm = comp(Fbp, unreal.SkeletalMeshComponent, 'Mesh')
    fm.set_editor_property('ld_max_draw_distance', 9500.0)   # CAND75r9: let distant Humpback Whales, Whale Sharks, Orcas & pelagics emerge smoothly out of the deep murk!
    # fishopt + v1.0.11: 30 Hz mesh tick, fixed skel bounds, URO, pose only when rendered, zero DFL/DynGI cost!
    fm.set_editor_property('enable_update_rate_optimizations', True)
    fm.set_editor_property('visibility_based_anim_tick_option', unreal.VisibilityBasedAnimTickOption.ONLY_TICK_POSE_WHEN_RENDERED)
    _fmt = fm.get_editor_property('primary_component_tick'); _fmt.set_editor_property('tick_interval', 0.033); fm.set_editor_property('primary_component_tick', _fmt)
    try:
        fm.set_editor_property('component_use_fixed_skel_bounds', True)
        fm.set_editor_property('affect_distance_field_lighting', False)
        fm.set_editor_property('affect_dynamic_indirect_lighting', False)
    except Exception:
        pass
    fm.set_editor_property('relative_scale3d', unreal.Vector(2.8, 2.8, 2.8)); fm.set_editor_property('cast_shadow', False)   # fix42c: 5 cm mesh read as dots; ~15 cm reef fish
    fm.set_editor_property('skeletal_mesh_asset', A('/Game/Shark/Fish/SK_CoralFish07/SK_CoralFish07/SkeletalMeshes/SK_CoralFish07'))
    fm.set_collision_enabled(unreal.CollisionEnabled.NO_COLLISION)
    try:
        fa = A('/Game/Shark/Fish/SK_CoralFish07/SK_CoralFish07/SkeletalMeshes/SK_CoralFish07_Anim')
        fm.set_editor_property('animation_mode', unreal.AnimationMode.ANIMATION_SINGLE_NODE)
        ad = fm.get_editor_property('animation_data'); ad.set_editor_property('anim_to_play', fa); ad.set_editor_property('saved_looping', True); ad.set_editor_property('saved_playing', True)
        fm.set_editor_property('animation_data', ad)
    except Exception as e: log('fish anim', e)
    # CAND75r8: Sharkopaedia soft studio showcase key light component directly on BP_SharkHUD (zero runtime UFunction path guesses!)
    plh = comp(Hbp, unreal.PointLightComponent, 'PaLightC75')
    plh.set_editor_property('intensity_units', unreal.LightUnits.UNITLESS)
    plh.set_editor_property('use_inverse_squared_falloff', False)
    plh.set_editor_property('light_falloff_exponent', 1.4)
    plh.set_editor_property('attenuation_radius', 1450.0)
    plh.set_editor_property('intensity', 16.0)
    plh.set_editor_property('light_color', unreal.Color(224, 245, 255, 255))
    plh.set_editor_property('cast_shadows', False)
    plh.set_editor_property('visible', False)
except Exception:
    log('COMP FAIL', traceback.format_exc())
for b in (GMbp, Dbp, Sbp, Pbp, Bbp, Fbp, Hbp): BEL.compile_blueprint(b)
# function shells (so other BPs can call them)
SP54_TAIL = ['spine_02', 'spine_03', 'spine_04', 'spine_05', 'spine_06', 'spine_07', 'spine_08', 'spine_09', 'spine_10', 'caudal']   # SPINE54 follow chain (hub = spine_01 = actor)
SP54_HEAD = [('neck', 1.0), ('head', 0.0)]   # SPINE54 v7: head/nose rigid on the neck; the whole front (neck pivot) leads, no nose kink
_RT54 = T['rotator']
vars_(Sbp, [('Sp54On', R, '0'), ('Sp54Yu', R, '0'), ('Sp54HY', R, '0'), ('Sp54HP', R, '0'), ('Sp54Ph', R, '0'), ('Sp54WE', R, '0'), ('Sp54WP', R, '0'), ('Sp54HM', R, '1'), ('Sp54RM', R, '1'), ('Sp54SZ', R, '1'), ('Sp54PM', R, '1'), ('Sp54WM', R, '1'), ('Sp54BY', R, '0'), ('Sp54BP', R, '0'), ('Sp54YS', R, '0'), ('Sp54PV', R, '0'), ('Sp54AP0', R, '0'), ('Sp54PA', R, '1')] + [('Sp54Y%d' % i, R, '0') for i in range(1, 11)] + [('Sp54P%d' % i, R, '0') for i in range(1, 11)]
      + [('Sp54R_' + b, _RT54, '') for b in [h for h, _ in SP54_HEAD] + SP54_TAIL])
def sp54_(g, dy, tp, b2f):
    # SPINE54: path-following spine. The actor is the hub (spine_01); each tail segment follows the hub heading/pitch through a first-order lag chain
    # (stage delay = segment length / speed), so the tail traces the path the head swam instead of swinging about the centre; neck/head lead toward
    # the wanted heading/pitch. Writes Sp54R_<bone> rotators (bone-space additive, read by ABP_Spine54_<rig> post-process AnimBP) + Sp54On alpha.
    gm = lambda k: g.oget(g.get('GM'), k, GCP)
    g.set('Sp54On', g.expr('max(0.0, min(1.0, q)) * (1.0 - d)', q=gm('Spine54'), d=b2f(g, g.get('Dead'))))   # CAND75: keep living spine thrashing during grab too!
    g.set('Sp54Yu', g.expr('Sp54Yu + YawVel * Dt'))
    ap_ = g.pure(KM + ':BreakRotator', InRot=g.pure('/Script/Engine.Actor:K2_GetActorRotation'))['Pitch']
    a_ = g.pure(KM + ':FClamp', Value=g.expr('Dt * max(Speed * SpdS, 60.0) * 11.0 / max(60.0, 2.0 * HalfLen * ScaleK) * k', k=gm('Sp54Rate')), Min=0.0, Max=1.0)
    ap_a_ = g.pure(KM + ':FClamp', Value=g.expr('Dt * max(Speed * SpdS, 60.0) * 11.0 / max(60.0, 2.0 * HalfLen * ScaleK) * k * Sp54PM', k=gm('Sp54RateP')), Min=0.0, Max=1.0)   # v3: pitch has its own (faster) lag so the tail does not overhang at level-off
    # v4 per-species: head gain (Sp54Head<W|B|M>) and rear-half bend weight (Sp54Rear<W|B|M>) picked by the Species asset name (white / bull / mako); other species 1.0
    spn_ = g.pure('/Script/Engine.KismetSystemLibrary:GetDisplayName', Object=g.get('Species'))
    isw_ = b2f(g, g.pure(KStr + ':Contains', SearchIn=spn_, Substring='white')); isb_ = b2f(g, g.pure(KStr + ':Contains', SearchIn=spn_, Substring='bull')); ism_ = b2f(g, g.pure(KStr + ':Contains', SearchIn=spn_, Substring='mako'))
    g.set('Sp54HM', g.expr('1.0 + iw * (hw - 1.0) + ib * (hb - 1.0) + im * (hm - 1.0)', iw=isw_, ib=isb_, im=ism_, hw=gm('Sp54HeadW'), hb=gm('Sp54HeadB'), hm=gm('Sp54HeadM')))
    g.set('Sp54RM', g.expr('1.0 + iw * (rw - 1.0) + ib * (rb - 1.0) + im * (rm - 1.0)', iw=isw_, ib=isb_, im=ism_, rw=gm('Sp54RearW'), rb=gm('Sp54RearB'), rm=gm('Sp54RearM')))
    g.set('Sp54PM', g.expr('1.0 + iw * (pw - 1.0) + ib * (pb - 1.0) + im * (pm - 1.0)', iw=isw_, ib=isb_, im=ism_, pw=gm('Sp54RatePW'), pb=gm('Sp54RatePB'), pm=gm('Sp54RatePM')))   # v6
    g.set('Sp54WM', g.expr('1.0 + iw * (aw - 1.0) + ib * (ab - 1.0) + im * (am - 1.0)', iw=isw_, ib=isb_, im=ism_, aw=gm('Sp54WaveAW'), ab=gm('Sp54WaveAB'), am=gm('Sp54WaveAM')))   # v6
    # v7c per-species pitch-arc scale (author); tiger / megalodon matched by asset name too
    ist_ = b2f(g, g.pure(KStr + ':Contains', SearchIn=spn_, Substring='tiger')); isg_ = b2f(g, g.pure(KStr + ':Contains', SearchIn=spn_, Substring='megalodon'))
    g.set('Sp54RM', g.expr('Sp54RM * (1.0 - 0.38 * ig)', ig=isg_))   # CAND75r2: heavy Megalodon rear mass, no loose tail whip
    g.set('Sp54WM', g.expr('Sp54WM * (1.0 - 0.65 * ig)', ig=isg_))   # CAND75r2: damped additive wave on Megalodon so BS20 stride dominates cleanly
    g.set('Sp54PA', g.expr('1.0 + iw * (aw - 1.0) + ib * (ab - 1.0) + im * (am - 1.0) + it * (at - 1.0) + ig * (ag - 1.0)', iw=isw_, ib=isb_, im=ism_, it=ist_, ig=isg_, aw=gm('Sp54PArcW'), ab=gm('Sp54PArcB'), am=gm('Sp54PArcM'), at=gm('Sp54PArcT'), ag=gm('Sp54PArcG')))
    py_, pp_ = g.get('Sp54Yu'), ap_
    # v2 travelling wave (S-curve down the body), gated by turn rate (yaw) and by the pitch lag (climb/dive); 0 in a straight cruise so the BS20 flap is untouched
    # v5 size scaling (author): big sharks get a slower, broader body wave; Mako-size (HalfLen ~160) = 1.0. Yaw-rate caps / speed untouched.
    # v7 banana (author): explicit constant-curvature arc. Per-segment angle = path curvature * segment length = YawVel * seg / speed (deg),
    # same for pitch from the actor pitch rate; applied uniformly down the body (rear, minus) and to the front pivot (neck, plus). Big sharks: lower yaw rate -> broader arc.
    seg_ = g.expr('2.0 * HalfLen * ScaleK / 11.0 / max(Speed * SpdS, 60.0)')
    g.set('Sp54BY', g.pure(KM + ':FInterpTo', Current=g.get('Sp54BY'), Target=g.expr('YawVel * s', s=seg_), DeltaTime=g.get('Dt'), InterpSpeed=2.8))
    g.set('Sp54PV', g.pure(KM + ':FInterpTo', Current=g.get('Sp54PV'), Target=g.get('PitchVel'), DeltaTime=g.get('Dt'), InterpSpeed=3.2))   # R18: directly driven by damped PitchVel (zero dt-derivative jitter!)
    g.set('Sp54AP0', ap_)
    g.set('Sp54BP', g.expr('max(0.0 - 6.0, min(6.0, Sp54PV * s))', s=seg_))
    g.set('Sp54YS', g.pure(KM + ':FInterpTo', Current=g.get('Sp54YS'), Target=g.get('YawVel'), DeltaTime=g.get('Dt'), InterpSpeed=1.0))
    g.set('Sp54SZ', g.pure(KM + ':FClamp', Value=g.expr('sqrt(r / max(60.0, HalfLen * ScaleK))', r=gm('Sp54SizeRef')), Min=gm('Sp54SizeMin'), Max=1.0))
    # CAND75r2: lock spine travelling-wave frequency directly to physical stride RateS / 2.2 Hz so tail beats ALWAYS match forward speed & body length (never flappy on Megalodon!)
    g.set('Sp54Ph', g.expr('Sp54Ph + Dt * ((max(0.22, RateS) / 2.2) * (0.88 + 0.12 * Sp54SZ) + 1.10 * G35W) * 6.2832'))
    g.set('Sp54WE', g.pure(KM + ':FInterpTo', Current=g.get('Sp54WE'), Target=g.pure(KM + ':FClamp', Value=g.expr('max((0.12 + 0.22 * min(1.5, max(0.0, SpdS * max(1.0, SpeedMul34) - 0.70))) * (1.0 - 0.72 * ig) + 0.95 * G35W, (abs(YawVel - Sp54YS) * wt + ws * abs(YawVel)) / max(1.0, r * (1.0 - q + q * Sp54SZ * Sp54SZ)))', ig=isg_, r=gm('Sp54WaveRef'), q=gm('Sp54WaveYRef'), wt=gm('Sp54WaveT'), ws=gm('Sp54WaveSus')), Min=0.0, Max=1.25), DeltaTime=g.get('Dt'), InterpSpeed=2.8))
    g.set('Sp54WP', g.pure(KM + ':FInterpTo', Current=g.get('Sp54WP'), Target=g.pure(KM + ':FClamp', Value=g.expr('abs(c - Sp54P3) / max(0.1, r)', c=ap_, r=gm('Sp54WaveRefP')), Min=0.0, Max=1.0), DeltaTime=g.get('Dt'), InterpSpeed=2.4))
    for i, bn in enumerate(SP54_TAIL, 1):
        g.set('Sp54Y%d' % i, g.expr('c + (p - c) * a', c=g.get('Sp54Y%d' % i), p=py_, a=a_))
        g.set('Sp54P%d' % i, g.expr('c + (p - c) * a', c=g.get('Sp54P%d' % i), p=pp_, a=ap_a_))
        wr_ = '(0.35 + 0.065 * %d.0)' % i; rw_ = '%.3f' % max(0.0, min(1.0, (i - 4) / 6.0))   # v4 rear-half weight ramp (joints 5..10)
        jy_ = g.expr('max(0.0 - jm, min(jm, (max(0.0 - m, min(m, (c - p) * k)) - bk * Sp54BY) * Tw58E * s + f + wa * Sp54WM * Sp54WE * (1.0 - wg * Gl55) * ' + wr_ + ' * sin(Sp54Ph - %d.0 * wk * Sp54SZ))) * Sp54On * (1.0 + (Sp54RM - 1.0) * ' % i + rw_ + ')', c=g.get('Sp54Y%d' % i), p=py_, k=gm('Sp54YawK'), m=gm('Sp54SegMaxY'), s=gm('Sp54SgnY'), f=gm('Sp54ForceY'), wa=gm('Sp54WaveA'), wk=gm('Sp54WaveK'), jm=gm('Sp54JMaxY'), bk=gm('Sp54ArcY'), wg=gm('Gl55WaveK'))
        jp_ = g.expr('max(0.0 - jm, min(jm, (max(0.0 - m, min(m, (c - p) * k)) - bk * Sp54BP) * s + f + wa * Sp54WM * wq * Sp54WP * ' + wr_ + ' * sin(Sp54Ph - %d.0 * wk * Sp54SZ))) * Sp54On * Sp54PA' % i, c=g.get('Sp54P%d' % i), p=pp_, k=gm('Sp54PitchK'), m=gm('Sp54SegMaxP'), s=gm('Sp54SgnP'), f=gm('Sp54ForceP'), wa=gm('Sp54WaveA'), wq=gm('Sp54WaveP'), wk=gm('Sp54WaveK'), jm=gm('Sp54JMaxP'), bk=gm('Sp54BanKP'))
        g.set('Sp54R_' + bn, g.pure(KM + ':MakeRotator', Roll=jp_, Pitch=0.0, Yaw=jy_))
        py_, pp_ = g.get('Sp54Y%d' % i), g.get('Sp54P%d' % i)
    g.set('Sp54HY', g.pure(KM + ':FInterpTo', Current=g.get('Sp54HY'), Target=g.pure(KM + ':FClamp', Value=g.expr('d * k * Sp54HM', d=dy, k=gm('Sp54HeadK')), Min=g.expr('0.0 - m * Sp54HM', m=gm('Sp54HeadMaxY')), Max=g.expr('m * Sp54HM', m=gm('Sp54HeadMaxY'))), DeltaTime=g.get('Dt'), InterpSpeed=2.8))
    g.set('Sp54HP', g.pure(KM + ':FInterpTo', Current=g.get('Sp54HP'), Target=g.pure(KM + ':FClamp', Value=g.expr('(t - c) * k * Sp54HM', t=tp, c=ap_, k=gm('Sp54HeadK')), Min=g.expr('0.0 - m * Sp54HM', m=gm('Sp54HeadMaxP')), Max=g.expr('m * Sp54HM', m=gm('Sp54HeadMaxP'))), DeltaTime=g.get('Dt'), InterpSpeed=2.8))
    for bn, w in SP54_HEAD:
        g.set('Sp54R_' + bn, g.pure(KM + ':MakeRotator', Roll=g.expr('(Sp54HP + n * (kp + bp) * Sp54BP) * w * s * Sp54On', w=w, s=gm('Sp54SgnP'), n=gm('Sp54BanN'), kp=gm('Sp54PitchK'), bp=gm('Sp54BanKP')), Pitch=0.0, Yaw=g.expr('max(0.0 - 14.0, min(14.0, Sp54HY + n * (1.0 + bk) * Sp54BY)) * w * s * Sp54On', w=w, s=gm('Sp54SgnY'), n=gm('Sp54BanN'), bk=gm('Sp54ArcY'))))
def shell(bp, name, inputs=(), outputs=(), pure=False):
    return fn(bp, name, inputs, outputs, pure)
fs_spawn = shell(FSbp, 'SpawnSchool'); fs_desp = shell(FSbp, 'DespawnSchool')   # fix45 fish
gm_start = shell(GMbp, 'StartHunt')
gm_kill = shell(GMbp, 'SharkKilled', [('KScore', R), ('KText', S)])
gm_end = shell(GMbp, 'EndMission', [('Win', B), ('Reason', I)])
gm_area = shell(GMbp, 'CareerArea', [('Kind', I)])   # C1 career
gm_bite = shell(GMbp, 'BiteMult', outputs=[('M', R)], pure=True)
gm_dmg = shell(GMbp, 'ToSharkMult', outputs=[('M', R)], pure=True)
gm_spd = shell(GMbp, 'SharkSpeedMult', outputs=[('M', R)], pure=True)
gm_dinit = shell(GMbp, 'DevInit')
gm_dapp = shell(GMbp, 'DevApply')
gm_dsav = shell(GMbp, 'DevSave')
gm_drst = shell(GMbp, 'DevReset')
gm_dact = shell(GMbp, 'DevAction', [('Act', I)])
gm_ubri = shell(GMbp, 'ApplyUserBri', [('Bri', R), ('WBri', R)])
d_bite = shell(Dbp, 'ApplyBite', [('Dmg', R)])
d_res = shell(Dbp, 'Resupply', [('AddO2', R), ('AddAmmo', I), ('AddHP', R)])
d_fire = shell(Dbp, 'Fire')
d_die = shell(Dbp, 'Die', [('Reason', I)])
d_equip = shell(Dbp, 'Equip')
d_msg = shell(Dbp, 'ShowMsg', [('Text', S), ('Secs', R)])
d_light = shell(Dbp, 'ToggleLight')   # S25 F
s_hit = shell(Sbp, 'TakeHit', [('Dir', R), ('DRate', R), ('DLen', R), ('DDelay', R), ('HitLoc', V), ('UseZones', B)])
s_die = shell(Sbp, 'Die')
s_decide = shell(Sbp, 'Decide')
s_init = shell(Sbp, 'InitSpecies')
b_try = shell(Bbp, 'TryResupply29', [('Dv', OBJ(Dc))])
for b in (GMbp, Dbp, Sbp, Bbp): BEL.compile_blueprint(b)
log('shells compiled')
def cat(g, *parts):
    cur = parts[0]
    for p_ in parts[1:]:
        cur = g.pure(KStr + ':Concat_StrStr', A=cur, B=p_)
    return cur
def i2s_(v): return g.pure(KStr + ':Conv_IntToString', InInt=v)   # C1
# ============ 2. GameMode graphs
def spawn(g, cls, loc, rot=None):
    tr = g.pure(KM + ':MakeTransform', Location=loc, Rotation=rot, Scale=g.vec(1, 1, 1)) if rot is not None else g.pure(KM + ':MakeTransform', Location=loc, Scale=g.vec(1, 1, 1))
    b = g.call(GS + ':BeginDeferredActorSpawnFromClass', ActorClass=cls.get_path_name(), SpawnTransform=tr, CollisionHandlingOverride='AlwaysSpawn')
    return b, tr
def finish(g, b, tr):
    return g.call(GS + ':FinishSpawningActor', Actor=b['ReturnValue'], SpawnTransform=tr)
def blood(g, loc, big):   # presentation: blood puff + lingering cloud (BP_Blood)
    b_, t_ = spawn(g, BLc, loc)
    c_ = g.cast(b_['ReturnValue'], BLc, 'Actor', unreal.Actor)
    g.oset(g.castout(c_), 'Big', big, CP('BP_Blood'))
    finish(g, b_, t_)
try:
    g = gm_bite; g.ret(M=1.0)   # R31: exact per-class x difficulty bites-to-kill computed directly in BP_Shark:InitSpecies!
    g = gm_dmg; g.ret(M=g.expr('1.15 - 0.15*Difficulty - 0.05*Difficulty*(Difficulty-1.0)'))
    g = gm_spd; g.ret(M=g.expr('1.15 * (1.0 + 0.1*Difficulty)'))   # SPD15 (author): all sharks +15 % (base Speed -> cruise/attack/burst via SpdS)
    # StartHunt
    g = gm_start
    g.set('MatchState', 2); g.set('Kills', 0); g.set('Now', g.now())
    g.set('FleeAt', g.expr('Now + FleeTimeSec')); g.set('AttackAt', g.expr('Now + AttackTimeSec'))
    g.set('OpenRoamUntil', g.expr('Now + OpenRoamSec * OpenRoam36'))   # SPAWN36: ~30 s free-roam when dial on
    g.call(GS + ':SetGamePaused', bPaused=False)
    pc = g.pure(GS + ':GetPlayerController', PlayerIndex=0)
    g.set('bShowMouseCursor', False, '/Script/Engine.PlayerController', target=pc)
    g.call('/Script/UMG.WidgetBlueprintLibrary:SetInputMode_GameOnly', PlayerController=pc)
    pawn = g.pure(GS + ':GetPlayerPawn', PlayerIndex=0)
    c = g.cast(pawn, Dc, 'Actor', unreal.Actor)
    g.call(CP('BP_Diver') + ':Equip', self=g.castout(c))
    npin31_ = g.pure(KA + ':Array_Length', TargetArray=g.get('SpPinTypes31'))
    nrnd31_ = g.pure(KM + ':RandomIntegerInRange', Min=g.get('MinSharks'), Max=g.get('MaxSharks'))
    g.set('NSpawn', g.pure(KM + ':SelectInt', A=g.pure(KM + ':Clamp', Value=g.pure(KM + ':Max', A=nrnd31_, B=npin31_), Min=1, Max=g.pure(KM + ':Max', A=g.get('MaxSharks'), B=1)), B=nrnd31_, bPickA=g.expr('(CareerIdx < 0) && (p > 0)', p=npin31_)))
    g.call(GS + ':GetAllActorsWithTag', Tag='SharkSpawn')
    tagn = N(g, g.cur.get_owning_node())
    g.set('TmpArr', tagn['OutActors'])
    def body(idx):
        ln = g.pure(KA + ':Array_Length', TargetArray=g.get('TmpArr'))
        def have():
            mod = g.expr('i % n', i=idx, n=ln)
            it = g.pure(KA + ':Array_Get', TargetArray=g.get('TmpArr'), Index=mod)
            g.set('TmpLoc', g.pure('/Script/Engine.Actor:K2_GetActorLocation', self=it['Item']))
        def none():
            pl = g.pure('/Script/Engine.Actor:K2_GetActorLocation', self=pawn)
            ru = g.pure(KM + ':RandomUnitVector')
            g.set('TmpLoc', g.vadd(pl, g.vmul(ru, 3750.0)))
        g.IF(g.expr('n > 0', n=ln), have, none)
        g.set('SpRaw', g.get('TmpLoc'))   # los52b
        # out of sight at the start: never in front of the diver's view, never closer than 50 m (beyond the murk); keeps the original spawn when it already is
        pl_ = g.pure('/Script/Engine.Actor:K2_GetActorLocation', self=pawn); fw_ = g.brk(g.pure('/Script/Engine.Actor:GetActorForwardVector', self=pawn))
        d_ = g.brk(g.vsub(g.get('TmpLoc'), pl_))
        dl_ = g.pure(KM + ':Sqrt', A=g.expr('x*x + y*y + 0.01', x=d_['X'], y=d_['Y']))
        nx_ = g.expr('x / l', x=d_['X'], l=dl_); ny_ = g.expr('y / l', y=d_['Y'], l=dl_)
        dp_ = g.expr('a*c + b*d', a=nx_, b=ny_, c=fw_['X'], d=fw_['Y'])
        fl_ = g.pure(KM + ':Conv_BoolToDouble', InBool=g.expr('p > 0.0', p=dp_))
        mx_ = g.expr('a - 2.0 * p * f * c', a=nx_, p=dp_, f=fl_, c=fw_['X']); my_ = g.expr('a - 2.0 * p * f * c', a=ny_, p=dp_, f=fl_, c=fw_['Y'])
        r_ = g.pure(KM + ':FMax', A=dl_, B=3800.0)   # R23 #24: far initial spawn (>= 38 m out, well beyond murk for 30s calm start!)
        pb_ = g.brk(pl_)
        g.set('TmpLoc', g.vec(g.expr('px + x * r', px=pb_['X'], x=mx_, r=r_), g.expr('py + y * r', py=pb_['Y'], y=my_, r=r_), g.pure(KM + ':FMin', A=g.brk(g.get('TmpLoc'))['Z'], B=g.expr('s - m', s=g.get('WaterSurfaceZ'), m=g.get('SharkSurfMarginCm')))))
        # los52 + R23 #24 + R27 #31/#45 + R35 (#22 AfricaReef + ALL 16 maps): strict minimum spawn distance >= 2600 cm in verified open water!
        g.set('SpOK', False); g.set('BestSpD27', 0.0); g.set('BestSpLoc27', g.get('TmpLoc'))
        # Scan all level SharkSpawn points first for a guaranteed open-water fallback >= 2600 cm from diver!
        def scan_raw27(el, si):
            sl_r27 = g.pure('/Script/Engine.Actor:K2_GetActorLocation', self=el)
            sd_r27 = g.vdist(sl_r27, pl_)
            def take_r27():
                srb_ = g.brk(sl_r27)
                tr_r27 = g.call(KS + ':LineTraceSingle', Start=sl_r27, End=g.vec(srb_['X'], srb_['Y'], g.expr('s - 50.0', s=g.get('WaterSurfaceZ'))), TraceChannel='TraceTypeQuery1', bTraceComplex=True, DrawDebugType='None', bIgnoreSelf=True)
                g.IF(g.pure(KM + ':Not_PreBool', A=tr_r27['ReturnValue']), lambda: (g.set('BestSpD27', sd_r27), g.set('BestSpLoc27', sl_r27)))
            g.IF(g.expr('(d >= 2600.0) && (d > BestSpD27)', d=sd_r27), take_r27)
        g.FOREACH(g.get('TmpArr'), scan_raw27)
        def spraw_():   # original factory point accepted only if far enough (>= 32 m) and in clear open water
            sr_ = g.brk(g.get('SpRaw'))
            trR0 = g.call(KS + ':LineTraceSingle', Start=g.get('SpRaw'), End=g.vec(sr_['X'], sr_['Y'], g.expr('s - 50.0', s=g.get('WaterSurfaceZ'))), TraceChannel='TraceTypeQuery1', bTraceComplex=True, DrawDebugType='None', bIgnoreSelf=True)
            g.IF(g.pure(KM + ':Not_PreBool', A=trR0['ReturnValue']), lambda: (g.set('TmpLoc', g.get('SpRaw')), g.set('SpOK', True)))
        g.IF(g.expr('(d >= 3200.0) || ((p > 0.5) && (d >= 2600.0))', d=g.vdist(g.get('SpRaw'), pl_), p=g.get('PreferOrigSpawn36')), spraw_)
        def mir_():
            trS0 = g.call(KS + ':SphereTraceSingle', Start=g.vadd(pl_, g.vmul(g.vnorm(g.vsub(g.get('TmpLoc'), pl_)), 120.0)), End=g.get('TmpLoc'), Radius=60.0, TraceChannel='TraceTypeQuery1', bTraceComplex=True, DrawDebugType='None', bIgnoreSelf=True)
            g.IF(g.pure(KM + ':Not_PreBool', A=trS0['ReturnValue']), lambda: g.set('SpOK', True))
        g.IF(g.expr('!SpOK && (d >= 2600.0)', d=g.vdist(g.get('TmpLoc'), pl_)), mir_)
        def spcand(i):
            def tryc():
                g.set('SpA', g.expr('r * (1.4 + 1.75 * w)', r=g.pure(KM + ':RandomFloatInRange', Min=-1.0, Max=1.0), w=g.pure(KM + ':Conv_BoolToDouble', InBool=g.expr('i >= 8', i=i))))
                g.set('SpR', g.pure(KM + ':SelectFloat', A=g.pure(KM + ':RandomFloatInRange', Min=3500.0, Max=5200.0), B=g.pure(KM + ':RandomFloatInRange', Min=2600.0, Max=3600.0), bPickA=g.expr('i < 14', i=i)))
                fl2_ = g.pure(KM + ':Sqrt', A=g.expr('x*x + y*y + 0.0001', x=fw_['X'], y=fw_['Y']))
                bx_ = g.expr('0.0 - x / l', x=fw_['X'], l=fl2_); by_ = g.expr('0.0 - y / l', y=fw_['Y'], l=fl2_)
                pb2_ = g.brk(pl_)
                g.set('TmpCand', g.vec(g.expr('px + (bx * cos(SpA) - by * sin(SpA)) * SpR', px=pb2_['X'], bx=bx_, by=by_), g.expr('py + (bx * sin(SpA) + by * cos(SpA)) * SpR', py=pb2_['Y'], bx=bx_, by=by_),
                                       g.pure(KM + ':FMin', A=g.expr('pz + z', pz=pb2_['Z'], z=g.pure(KM + ':RandomFloatInRange', Min=-300.0, Max=150.0)), B=g.expr('s - m', s=g.get('WaterSurfaceZ'), m=g.get('SharkSurfMarginCm')))))
                st_c27_ = g.vadd(pl_, g.vmul(g.vnorm(g.vsub(g.get('TmpCand'), pl_)), 120.0))
                trS = g.call(KS + ':SphereTraceSingle', Start=st_c27_, End=g.get('TmpCand'), Radius=60.0, TraceChannel='TraceTypeQuery1', bTraceComplex=True, DrawDebugType='None', bIgnoreSelf=True)
                def chk_hit_far27():
                    hb_c27_ = g.pure(GS + ':BreakHitResult', Hit=trS['OutHit'])
                    hd_c27_ = g.vdist(pl_, hb_c27_['Location'])
                    clr_d27_ = g.expr('d - 280.0', d=hd_c27_)
                    g.IF(g.expr('(cd >= 2600.0) && (cd > BestSpD27)', cd=clr_d27_), lambda: (g.set('BestSpD27', clr_d27_), g.set('BestSpLoc27', g.vadd(pl_, g.vmul(g.vnorm(g.vsub(g.get('TmpCand'), pl_)), clr_d27_)))))
                g.IF(g.pure(KM + ':Not_PreBool', A=trS['ReturnValue']), lambda: (g.set('TmpLoc', g.get('TmpCand')), g.set('SpOK', True)), chk_hit_far27)
            g.IF(g.expr('!SpOK'), tryc)
        g.FOR(0, 23, spcand)
        # R35: Open-water ring sampler (bypasses canyon walls around PlayerStart like AfricaReef without shrinking distance below 2600 cm!)
        def sp_ring35(i):
            def try_r35():
                g.set('SpA', g.expr('r * (1.6 + 1.54 * w)', r=g.pure(KM + ':RandomFloatInRange', Min=-1.0, Max=1.0), w=g.pure(KM + ':Conv_BoolToDouble', InBool=g.expr('i >= 8', i=i))))
                g.set('SpR', g.pure(KM + ':RandomFloatInRange', Min=2800.0, Max=5200.0))
                fl35_ = g.pure(KM + ':Sqrt', A=g.expr('x*x + y*y + 0.0001', x=fw_['X'], y=fw_['Y']))
                bx35_ = g.expr('0.0 - x / l', x=fw_['X'], l=fl35_); by35_ = g.expr('0.0 - y / l', y=fw_['Y'], l=fl35_)
                pb35_ = g.brk(pl_)
                cx35_ = g.expr('px + (bx * cos(SpA) - by * sin(SpA)) * SpR', px=pb35_['X'], bx=bx35_, by=by35_)
                cy35_ = g.expr('py + (bx * sin(SpA) + by * cos(SpA)) * SpR', py=pb35_['Y'], bx=bx35_, by=by35_)
                wz35_ = g.get('WaterSurfaceZ')
                trDn35_ = g.call(KS + ':LineTraceSingle', Start=g.vec(cx35_, cy35_, g.expr('q_w - 80.0', q_w=wz35_)), End=g.vec(cx35_, cy35_, g.expr('q_w - 5000.0', q_w=wz35_)), TraceChannel='TraceTypeQuery1', bTraceComplex=True, DrawDebugType='None', bIgnoreSelf=True)
                fz35_ = g.pure(KM + ':SelectFloat', A=g.brk(g.pure(GS + ':BreakHitResult', Hit=trDn35_['OutHit'])['Location'])['Z'], B=g.expr('q_w - 2500.0', q_w=wz35_), bPickA=trDn35_['ReturnValue'])
                def chk_col35():
                    zmax35_ = g.expr('q_w - max(220.0, SharkSurfMarginCm)', q_w=wz35_)
                    zmin35_ = g.expr('q_f + 220.0', q_f=fz35_)
                    cz35_ = g.pure(KM + ':FClamp', Value=g.pure(KM + ':FMin', A=pb35_['Z'], B=zmax35_), Min=zmin35_, Max=zmax35_)
                    g.set('TmpCand', g.vec(cx35_, cy35_, cz35_))
                    trUp35_ = g.call(KS + ':LineTraceSingle', Start=g.get('TmpCand'), End=g.vec(cx35_, cy35_, g.expr('q_w - 40.0', q_w=wz35_)), TraceChannel='TraceTypeQuery1', bTraceComplex=True, DrawDebugType='None', bIgnoreSelf=True)
                    trLoc35_ = g.call(KS + ':SphereTraceSingle', Start=g.vec(cx35_, cy35_, g.expr('q_z - 10.0', q_z=cz35_)), End=g.vec(cx35_, cy35_, g.expr('q_z + 10.0', q_z=cz35_)), Radius=150.0, TraceChannel='TraceTypeQuery1', bTraceComplex=True, DrawDebugType='None', bIgnoreSelf=True)
                    g.IF(g.expr('!u && !l && (d >= 2600.0)', u=trUp35_['ReturnValue'], l=trLoc35_['ReturnValue'], d=g.vdist(g.get('TmpCand'), pl_)),
                         lambda: (g.set('TmpLoc', g.get('TmpCand')), g.set('SpOK', True)))
                g.IF(g.expr('(q_w - q_f) >= 480.0', q_w=wz35_, q_f=fz35_), chk_col35)
            g.IF(g.expr('!SpOK'), try_r35)
        g.FOR(0, 23, sp_ring35)
        g.IF(g.expr('!SpOK && (BestSpD27 >= 2600.0)'), lambda: (g.set('TmpLoc', g.get('BestSpLoc27')), g.set('SpOK', True)))
        # Last-resort on ultra-compact maps: pick farthest clear SharkSpawn across entire map
        def scan_any35(el, si):
            sl_a35 = g.pure('/Script/Engine.Actor:K2_GetActorLocation', self=el)
            sd_a35 = g.vdist(sl_a35, pl_)
            def take_a35():
                sab_ = g.brk(sl_a35)
                tr_a35 = g.call(KS + ':LineTraceSingle', Start=sl_a35, End=g.vec(sab_['X'], sab_['Y'], g.expr('s - 50.0', s=g.get('WaterSurfaceZ'))), TraceChannel='TraceTypeQuery1', bTraceComplex=True, DrawDebugType='None', bIgnoreSelf=True)
                g.IF(g.pure(KM + ':Not_PreBool', A=tr_a35['ReturnValue']), lambda: (g.set('BestSpD27', sd_a35), g.set('BestSpLoc27', sl_a35)))
            g.IF(g.expr('d > BestSpD27', d=sd_a35), take_a35)
        g.IF(g.expr('!SpOK'), lambda: (g.FOREACH(g.get('TmpArr'), scan_any35), g.IF(g.expr('BestSpD27 > 0.0'), lambda: (g.set('TmpLoc', g.get('BestSpLoc27')), g.set('SpOK', True)))))
        g.IF(g.expr('(d < 2600.0) && (BestSpD27 > d)', d=g.vdist(g.get('TmpLoc'), pl_)), lambda: g.set('TmpLoc', g.get('BestSpLoc27')))
        g.call(KS + ':PrintString', InString=cat(g, '[spawn] los52 ok=', g.pure('/Script/Engine.KismetStringLibrary:Conv_BoolToString', InBool=g.get('SpOK')), ' at ', g.pure('/Script/Engine.KismetStringLibrary:Conv_VectorToString', InVec=g.get('TmpLoc'))), bPrintToScreen=False, bPrintToLog=True)
        g.call(KS + ':PrintString', InString=cat(g, '[spawn] dist ', g.pure(KStr + ':Conv_DoubleToString', InDouble=r_), ' was ', g.pure(KStr + ':Conv_DoubleToString', InDouble=dl_), ' front ', g.pure(KStr + ':Conv_DoubleToString', InDouble=dp_)), bPrintToScreen=False, bPrintToLog=True)
        # CAND75r3 + R31: Spawn pinned species quantities first (Random missions), then draw from enabled pool; HARD CAP OF AT MOST 1 MEGALODON PER MISSION!
        nt = g.pure(KA + ':Array_Length', TargetArray=g.get('SharkTypes'))
        ri = g.pure(KM + ':RandomIntegerInRange', Min=0, Max=g.expr('max(0, n - 1)', n=nt))
        ri = g.pure(KM + ':SelectInt', A=g.pure(KM + ':Percent_IntInt', A=idx, B=g.pure(KM + ':Max', A=nt, B=1)), B=ri, bPickA=g.expr('CareerIdx >= 0'))   # C1 career: one of each level_controller shark, in order
        sp = g.pure(KA + ':Array_Get', TargetArray=g.get('SharkTypes'), Index=ri)
        g.set('PickSp75', sp['Item'])
        npin_b31_ = g.pure(KA + ':Array_Length', TargetArray=g.get('SpPinTypes31'))
        g.IF(g.expr('(CareerIdx < 0) && (i < p)', i=idx, p=npin_b31_), lambda: g.set('PickSp75', g.pure(KA + ':Array_Get', TargetArray=g.get('SpPinTypes31'), Index=idx)['Item']))
        g.set('AltFound75', True)
        is_meg75 = g.pure(KStr + ':Contains', SearchIn=g.pure(KS + ':GetObjectName', Object=g.get('PickSp75')), Substring='megalodon', bUseCase=False, bSearchFromEnd=False)
        def reroll_meg75():
            g.set('AltFound75', False)
            def scan_alt75(k):
                def chk_alt75():
                    cand75 = g.pure(KA + ':Array_Get', TargetArray=g.get('SharkTypes'), Index=k)['Item']
                    cmeg75 = g.pure(KStr + ':Contains', SearchIn=g.pure(KS + ':GetObjectName', Object=cand75), Substring='megalodon', bUseCase=False, bSearchFromEnd=False)
                    g.IF(g.pure(KM + ':Not_PreBool', A=cmeg75), lambda: (g.set('PickSp75', cand75), g.set('AltFound75', True)))
                g.IF(g.expr('!AltFound75'), chk_alt75)
            g.FOR(0, g.expr('n - 1', n=nt), scan_alt75)
            g.IF(g.expr('!AltFound75'), lambda: g.call(KS + ':PrintString', InString='[hunt] meg cap=1: skipping extra megalodon (only meg in pool)', bPrintToScreen=False, bPrintToLog=True))
        g.IF(g.expr('m && s', m=is_meg75, s=g.get('MegSpawned75')), reroll_meg75,
             lambda: g.IF(is_meg75, lambda: g.set('MegSpawned75', True)))
        def do_spawn75():
            b, tr = spawn(g, Sc, g.get('TmpLoc'))
            sc = g.cast(b['ReturnValue'], Sc, 'Actor', unreal.Actor)
            g.oset(g.castout(sc), 'Species', g.get('PickSp75'), CP('BP_Shark'))
            finish(g, b, tr)
            g.call(CP('BP_Shark') + ':InitSpecies', self=g.castout(sc))
            g.set('SpawnedCnt75', g.expr('SpawnedCnt75 + 1'))
            g.call(KS + ':PrintString', InString=cat(g, '[hunt] spawned ', g.pure(KS + ':GetObjectName', Object=g.get('PickSp75'))), bPrintToScreen=False, bPrintToLog=True)
        g.IF(g.get('AltFound75'), do_spawn75)
    g.set('MegSpawned75', False); g.set('SpawnedCnt75', 0)
    g.FOR(0, g.expr('n - 1', n=g.get('NSpawn')), body)
    g.set('SharkCount', g.expr('max(1, SpawnedCnt75)')); g.set('KillsRequired', g.expr('max(1, SpawnedCnt75)'))
    def car_():   # C1 career: msk_succ kill count (0 = quest mission, kills never end it) + secret / quest volumes, from the HUD mission table
        hc_ = g.cast(g.call('/Script/Engine.PlayerController:GetHUD', self=g.pure(GS + ':GetPlayerController', PlayerIndex=0))['ReturnValue'], Hc, 'Actor', unreal.Actor)
        hu_ = g.castout(hc_); HP_ = CP('BP_SharkHUD')
        g.set('KillsRequired', g.pure(KA + ':Array_Get', TargetArray=g.oget(hu_, 'CarKills', HP_), Index=g.get('CareerIdx'))['Item'])
        def area_(k):
            ai_ = g.expr('c * 2 + k', c=g.get('CareerIdx'), k=k)
            e_ = g.pure(KA + ':Array_Get', TargetArray=g.oget(hu_, 'CarBoxE', HP_), Index=ai_)['Item']
            def mk_():
                ab_, at_ = spawn(g, CAc, g.pure(KA + ':Array_Get', TargetArray=g.oget(hu_, 'CarBoxC', HP_), Index=ai_)['Item'])
                ac_ = g.cast(ab_['ReturnValue'], CAc, 'Actor', unreal.Actor)
                g.oset(g.castout(ac_), 'Kind', k, CP('BP_CareerArea')); g.oset(g.castout(ac_), 'Ext', e_, CP('BP_CareerArea'))
                finish(g, ab_, at_)
                g.call(KS + ':PrintString', InString=cat(g, '[career] area kind ', i2s_(k), ' at ', g.pure(KStr + ':Conv_VectorToString', InVec=g.loc(g.castout(ac_))), ' ext ', g.pure(KStr + ':Conv_VectorToString', InVec=e_)), bPrintToScreen=False, bPrintToLog=True)
            g.IF(g.expr('x > 0.0', x=g.brk(e_)['X']), mk_)
        g.FOR(0, 1, area_)
        g.call(KS + ':PrintString', InString=cat(g, '[career] mission ', i2s_(g.get('CareerIdx')), ' kills required ', i2s_(g.get('KillsRequired')), ' sharks ', i2s_(g.get('NSpawn'))), bPrintToScreen=False, bPrintToLog=True)
    g.IF(g.expr('CareerIdx >= 0'), car_)
    # fish herds + resupply boats placed by the level import (tags)
    def fish():
        g.set('EcoCnt75', 0)
        g.call(GS + ':GetAllActorsWithTag', Tag='FishHerd'); fh = N(g, g.cur.get_owning_node())
        def spawn_eco75(loc_v, ekind, rad_xy, dz_lo, dz_hi):
            ru_e = g.brk(g.pure(KM + ':RandomUnitVector')); lb_e = g.brk(loc_v)
            z_e = g.pure(KM + ':FMin', A=g.expr('z + dz', z=lb_e['Z'], dz=g.pure(KM + ':RandomFloatInRange', Min=dz_lo, Max=dz_hi)), B=g.expr('s - 210.0', s=g.get('WaterSurfaceZ')))
            p_e = g.vec(g.expr('x + r * u', x=lb_e['X'], r=rad_xy, u=ru_e['X']), g.expr('y + r * v', y=lb_e['Y'], r=rad_xy, v=ru_e['Y']), z_e)
            eb_, etr_ = spawn(g, Fc, p_e)
            ec_ = g.cast(eb_['ReturnValue'], Fc, 'Actor', unreal.Actor)
            g.oset(g.castout(ec_), 'EcoKind', ekind, CP('BP_Fish'))
            finish(g, eb_, etr_)
            g.set('EcoCnt75', g.expr('EcoCnt75 + 1'))
        def each(el, i):
            loc = g.pure('/Script/Engine.Actor:K2_GetActorLocation', self=el)
            def inner(k):
                ru = g.pure(KM + ':RandomUnitVector')
                b, tr = spawn(g, Fc, g.vadd(loc, g.vmul(ru, 180.0))); finish(g, b, tr)
            g.FOR(1, g.get('FishPerHerd'), inner)
            # ambient life: one ray / turtle / jellyfish per herd (cycling), harmless, flees diver and sharks
            ru2 = g.brk(g.pure(KM + ':RandomUnitVector')); lb_ = g.brk(loc)
            kd_ = g.pure(KM + ':Percent_IntInt', A=i, B=3)
            jz_ = g.pure(KM + ':FMin', A=g.expr('z + 250.0 * j', z=lb_['Z'], j=g.pure(KM + ':Conv_BoolToDouble', InBool=g.pure(KM + ':EqualEqual_IntInt', A=kd_, B=2))), B=g.expr('s - 180.0', s=g.get('WaterSurfaceZ')))
            cb_, ctr_ = spawn(g, Cc, g.vec(g.expr('x + 450.0 * u', x=lb_['X'], u=ru2['X']), g.expr('y + 450.0 * v', y=lb_['Y'], v=ru2['Y']), jz_))
            cc_ = g.cast(cb_['ReturnValue'], Cc, 'Actor', unreal.Actor)
            g.oset(g.castout(cc_), 'Kind', kd_, CP('BP_Critter'))
            finish(g, cb_, ctr_)
            # CAND75r8b/r9 BIOME-AWARE LIVING OCEAN ECOLOGY: 100% authentic native Test29/Fidelity species — STRICTLY GATED ON GAME MODE = ENHANCED (EnhOn)!
            def eco_enh9():
                lv75_ = g.call(GS + ':GetCurrentLevelName', bRemovePrefixString=True)['ReturnValue']
                has_lv = lambda sub: g.pure(KStr + ':Contains', SearchIn=lv75_, Substring=sub, bUseCase=False, bSearchFromEnd=False)
                is_dark75 = g.expr('a || b || c || d || e || f', a=has_lv('CrackCanyon'), b=has_lv('Mystery'), c=has_lv('CubaCaves'), d=has_lv('FloridaPlatform'), e=has_lv('MontereyReef'), f=has_lv('AustraliaReef'))
                no_dolph75 = g.expr('dk || sc', dk=is_dark75, sc=has_lv('SunkenCity'))
                def eco_dark75():
                    # Deep/dark/cave/night maps: sparser, eerie deep-water predators & bottom lurkers (NO dolphins, NO bright tropical reef fish!)
                    m4_ = g.pure(KM + ':Percent_IntInt', A=i, B=4)
                    g.IF(g.expr('m == 0', m=m4_), lambda: spawn_eco75(loc, 3, 480.0, -90.0, 60.0))    # Giant Grouper
                    g.IF(g.expr('m == 1', m=m4_), lambda: spawn_eco75(loc, 2, 720.0, 110.0, 320.0))   # Barracuda
                    g.IF(g.expr('m == 2', m=m4_), lambda: (spawn_eco75(loc, 8, 420.0, -110.0, 40.0), spawn_eco75(loc, 7, 380.0, -100.0, 40.0)))  # Moray Eel + Octopus
                    g.IF(g.expr('m == 3', m=m4_), lambda: spawn_eco75(loc, 4, 820.0, 160.0, 380.0))   # Deep Pelagic Tuna
                def eco_sun75():
                    # Sunlit coastal/reef/island/sunken-city maps: full rich ocean life!
                    m6_ = g.pure(KM + ':Percent_IntInt', A=i, B=6)
                    g.IF(g.expr('m == 0', m=m6_), lambda: (spawn_eco75(loc, 1, 750.0, 140.0, 420.0), spawn_eco75(loc, 10, 420.0, -40.0, 180.0)))   # Swordfish + CoralFish02
                    g.IF(g.expr('m == 1', m=m6_), lambda: (spawn_eco75(loc, 2, 650.0, 120.0, 360.0), spawn_eco75(loc, 2, 850.0, 160.0, 380.0)))    # Barracuda loose pair
                    g.IF(g.expr('m == 2', m=m6_), lambda: (spawn_eco75(loc, 3, 450.0, -90.0, 60.0),  spawn_eco75(loc, 11, 380.0, 0.0, 180.0)))     # Giant Grouper + CoralFish03
                    g.IF(g.expr('m == 3', m=m6_), lambda: (spawn_eco75(loc, 4, 800.0, 180.0, 440.0), spawn_eco75(loc, 5, 950.0, 200.0, 460.0)))    # Pelagic Tuna stream (Tunny01 + Tunny02)
                    g.IF(g.expr('m == 4', m=m6_), lambda: (spawn_eco75(loc, 8, 420.0, -110.0, 40.0), spawn_eco75(loc, 12, 360.0, 10.0, 190.0)))   # Moray Eel + Reef Bannerfish (CoralFish05)
                    g.IF(g.expr('m == 5', m=m6_), lambda: (spawn_eco75(loc, 6, 700.0, 110.0, 340.0), spawn_eco75(loc, 7, 380.0, -100.0, 40.0)))    # Pelagic Silemon + Seabed Octopus
                    m3_ = g.pure(KM + ':Percent_IntInt', A=i, B=3)
                    g.IF(g.expr('m == 0', m=m3_), lambda: spawn_eco75(loc, 13, 520.0, 20.0, 220.0))
                    g.IF(g.expr('m == 1', m=m3_), lambda: spawn_eco75(loc, 14, 520.0, 20.0, 220.0))
                    g.IF(g.expr('m == 2', m=m3_), lambda: spawn_eco75(loc, 15, 520.0, 20.0, 220.0))
                    # Graceful upper-water Dolphin pair strictly on sunlit open coastal/reef/island maps!
                    g.IF(g.expr('(idx == 0) && !nd', idx=i, nd=no_dolph75), lambda: (spawn_eco75(loc, 9, 900.0, 220.0, 480.0), spawn_eco75(loc, 9, 1050.0, 240.0, 500.0)))
                g.IF(is_dark75, lambda: g.IF(g.expr('EcoCnt75 < 18'), eco_dark75), lambda: g.IF(g.expr('EcoCnt75 < 34'), eco_sun75))
            g.IF(g.get('EnhOn'), eco_enh9)
        g.FOREACH(fh['OutActors'], each)
        # CAND75r9/r13 COLOSSAL OCEAN GIANTS (strictly straight-line outer-edge coasting!), DEEP-SEA JELLYFISH & SEAHORSES (Enhanced Mode ONLY!)
        def giants_enh9():
            lvg9_ = g.call(GS + ':GetCurrentLevelName', bRemovePrefixString=True)['ReturnValue']
            hg9 = lambda sub: g.pure(KStr + ':Contains', SearchIn=lvg9_, Substring=sub, bUseCase=False, bSearchFromEnd=False)
            plg9 = g.pure('/Script/Engine.Actor:K2_GetActorLocation', self=pawn)
            def spawn_giant14(ekind, ang_deg, rad_xy, z_lo, z_hi):
                dx_ = g.expr('r * c', r=rad_xy, c=g.pure(KM + ':DegCos', A=ang_deg))
                dy_ = g.expr('r * s', r=rad_xy, s=g.pure(KM + ':DegSin', A=ang_deg))
                lb_g = g.brk(plg9)
                z_g = g.pure(KM + ':FMin', A=g.pure(KM + ':RandomFloatInRange', Min=z_lo, Max=z_hi), B=g.expr('s - 320.0', s=g.get('WaterSurfaceZ')))
                p_g = g.vec(g.expr('x + d', x=lb_g['X'], d=dx_), g.expr('y + d', y=lb_g['Y'], d=dy_), z_g)
                # Straight-line tangent heading near outer edge so giant coasts smoothly across the distant horizon (never turns around!)
                tyaw_ = g.expr('a + 90.0', a=ang_deg)
                eb_, etr_ = spawn(g, Fc, p_g, g.pure(KM + ':MakeRotator', Roll=0.0, Pitch=0.0, Yaw=tyaw_))
                ec_ = g.cast(eb_['ReturnValue'], Fc, 'Actor', unreal.Actor)
                g.oset(g.castout(ec_), 'EcoKind', ekind, CP('BP_Fish'))
                finish(g, eb_, etr_)
            # Open deep waters: 1 distant Humpback Whale + 1 distant Whale Shark on OPPOSITE sides of the map (180 deg apart, far in the deep haze!)
            g.IF(g.expr('a || b || c', a=hg9('TahitiIsland'), b=hg9('HawaiiWreck'), c=hg9('Mystery')),
                 lambda: (spawn_giant14(16, 45.0, 4400.0, -760.0, -480.0), spawn_giant14(17, 225.0, 3900.0, -640.0, -380.0)))
            # CaribicReef already has its own ambience: spawn ONLY 1 distant Whale Shark far out (never 2 identical whales!)
            g.IF(hg9('CaribicReef'), lambda: spawn_giant14(17, 135.0, 4100.0, -640.0, -400.0))
            # Cold coastal waters: distant straight-line Orca pair widely spaced near outer edge
            g.IF(g.expr('a || b', a=hg9('MontereyReef'), b=hg9('CaliforniaBeach')),
                 lambda: (spawn_giant14(18, 60.0, 3900.0, -560.0, -340.0), spawn_giant14(18, 72.0, 4350.0, -620.0, -380.0)))
            # Sunlit coral reefs: delicate hovering Seahorses!
            g.IF(g.expr('a || b || c || d', a=hg9('CaribicReef'), b=hg9('PalauReef'), c=hg9('TahitiIsland'), d=hg9('AfricaReef')),
                 lambda: (spawn_eco75(plg9, 21, 900.0, -240.0, 40.0), spawn_eco75(plg9, 21, 1150.0, -220.0, 60.0), spawn_eco75(plg9, 21, 1350.0, -200.0, 50.0)))
            # CAND75r11: Tight reef-hugging colorful tropical fish pockets hovering right over the new coral bommies!
            g.call(GS + ':GetAllActorsWithTag', Tag='EnhProp9'); ep11_ = N(g, g.cur.get_owning_node())
            def reef_pkt11(el, idx):
                is_pick = g.expr('(m == 1) && (idx < 190)', m=g.pure(KM + ':Percent_IntInt', A=idx, B=38), idx=idx)
                def do_pkt():
                    cl11 = g.pure('/Script/Engine.Actor:K2_GetActorLocation', self=el)
                    ek11 = g.expr('10 + k', k=g.pure(KM + ':Percent_IntInt', A=idx, B=6))
                    spawn_eco75(cl11, ek11, 120.0, 65.0, 165.0)
                g.IF(is_pick, do_pkt)
            g.FOREACH(ep11_['OutActors'], reef_pkt11)
        g.IF(g.get('EnhOn'), giants_enh9)
    g.IF(g.get('SpawnFish'), fish)
    # R32 (Bug 00315): Cache all Whales & Orcas (placed BP_FidFish_Whale/Orca + EcoKind 16..18 giants) on GM so sharks smoothly avoid swimming through whales!
    g.call(KA + ':Array_Clear', TargetArray=g.get('Whales32'))
    for _wc_p in ('/Game/Shark/Test29/Fidelity/BP/Fish/BP_FidFish_Whale.BP_FidFish_Whale_C', '/Game/Shark/Test29/Fidelity/BP/Fish/BP_FidFish_Orca.BP_FidFish_Orca_C'):
        if eal.does_asset_exist(_wc_p.split('.')[0]):
            g.call(GS + ':GetAllActorsOfClass', ActorClass=_wc_p); _wa32 = N(g, g.cur.get_owning_node())
            g.FOREACH(_wa32['OutActors'], lambda el, i: g.call(KA + ':Array_AddUnique', TargetArray=g.get('Whales32'), NewItem=el))
    g.call(GS + ':GetAllActorsOfClass', ActorClass=Fc.get_path_name()); _wf32 = N(g, g.cur.get_owning_node())
    def _chk_g32(el, i):
        ek_ = g.oget(g.castout(g.cast(el, Fc, 'Actor', unreal.Actor)), 'EcoKind', CP('BP_Fish'))
        g.IF(g.expr('(e >= 16) && (e <= 18)', e=ek_), lambda: g.call(KA + ':Array_AddUnique', TargetArray=g.get('Whales32'), NewItem=el))
    g.FOREACH(_wf32['OutActors'], _chk_g32)
    # CAND75r9: Hide EnhProp9 atmospheric props (corals, seabed vents) when NOT in Enhanced mode!
    g.call(GS + ':GetAllActorsWithTag', Tag='EnhProp9'); ep9_ = N(g, g.cur.get_owning_node())
    g.FOREACH(ep9_['OutActors'], lambda el, i: g.call('/Script/Engine.Actor:SetActorHiddenInGame', self=el, bNewHidden=g.expr('!EnhOn')))
    # R20: Select biome-specific underwater soundscape ID (0=Reef Crackle, 1=Deep Wreck Surge, 3=Abyss Rumble) + gate rare whale calls STRICTLY to maps where live whales actually exist!
    lva9_ = g.call(GS + ':GetCurrentLevelName', bRemovePrefixString=True)['ReturnValue']
    ha9 = lambda sub: g.pure(KStr + ':Contains', SearchIn=lva9_, Substring=sub, bUseCase=False, bSearchFromEnd=False)
    g.set('AmbKind75', 0)
    g.IF(g.expr('a || b || c || d', a=ha9('HawaiiWreck'), b=ha9('CaribicWreck'), c=ha9('FloridaPlatform'), d=ha9('SunkenCity')), lambda: g.set('AmbKind75', 1))
    g.IF(g.expr('a || b || c', a=ha9('CrackCanyon'), b=ha9('CubaCaves'), c=ha9('Mystery')), lambda: g.set('AmbKind75', 3))
    g.set('AmbNext75', g.expr('Now + 12.0 + 8.0 * r', r=g.pure(KM + ':RandomFloat')))
    # Live Humpback Whales exist ONLY on: L_CaribicReef (2 placed BP_FidFish_Whale actors), plus L_TahitiIsland / L_HawaiiWreck / L_Mystery when Enhanced mode spawns EcoKind 16.
    g.set('HasWhale75', g.expr('cr || (e && (th || hw || my))', cr=ha9('CaribicReef'), e=g.get('EnhOn'), th=ha9('TahitiIsland'), hw=ha9('HawaiiWreck'), my=ha9('Mystery')))
    g.set('WhaleNext75', g.expr('Now + 25.0 + 25.0 * r', r=g.pure(KM + ':RandomFloat')))
    # CAND75r2 + R27 #30/#40 + R29 #15: cache ALL floating surface boats FIRST, then spawn hull-sized waterline BP_ResupplyBoat (works on L_Mystery SM_Boat & ALL maps!)
    g.call(KA + ':Array_Clear', TargetArray=g.get('BoatActors75'))
    g.call(KA + ':Array_Clear', TargetArray=g.get('BoatBaseLoc75'))
    g.call(KA + ':Array_Clear', TargetArray=g.get('BoatBaseRot75'))
    g.call(GS + ':GetAllActorsWithTag', Tag='RockBoat75'); rb75 = N(g, g.cur.get_owning_node())
    def reg_boat75(el, i):
        def add_b27():
            rc_b27_ = g.pure('/Script/Engine.Actor:K2_GetRootComponent', self=el)
            g.IF(g.pure(KS + ':IsValid', Object=rc_b27_), lambda: g.call('/Script/Engine.SceneComponent:SetMobility', self=rc_b27_, NewMobility='Movable'))
            g.call(KA + ':Array_Add', TargetArray=g.get('BoatActors75'), NewItem=el)
            g.call(KA + ':Array_Add', TargetArray=g.get('BoatBaseLoc75'), NewItem=g.pure('/Script/Engine.Actor:K2_GetActorLocation', self=el))
            g.call(KA + ':Array_Add', TargetArray=g.get('BoatBaseRot75'), NewItem=g.pure('/Script/Engine.Actor:K2_GetActorRotation', self=el))
        g.IF(g.pure(KM + ':Not_PreBool', A=g.pure(KA + ':Array_Contains', TargetArray=g.get('BoatActors75'), ItemToFind=el)), add_b27)
    g.FOREACH(rb75['OutActors'], reg_boat75)
    g.call(GS + ':GetAllActorsOfClass', ActorClass=unreal.StaticMeshActor.static_class().get_path_name()); sm_b27 = N(g, g.cur.get_owning_node())
    def scan_sm_boat27(el, i):
        an_b27 = g.pure(KS + ':GetObjectName', Object=el)
        sm_c27 = g.cast(el, unreal.StaticMeshActor.static_class(), 'Actor', unreal.Actor)
        smc_b27 = g.oget(g.castout(sm_c27), 'StaticMeshComponent', '/Script/Engine.StaticMeshActor')
        sm_obj27 = g.oget(smc_b27, 'StaticMesh', '/Script/Engine.StaticMeshComponent')
        mn_b27 = g.pure(KM + ':SelectString', A=g.pure(KS + ':GetObjectName', Object=sm_obj27), B='', bPickA=g.pure(KS + ':IsValid', Object=sm_obj27))
        bn_all27 = cat(g, an_b27, '_', mn_b27)
        has_b27 = g.pure(KStr + ':Contains', SearchIn=bn_all27, Substring='boat', bUseCase=False, bSearchFromEnd=False)
        is_bad27 = g.expr('a || b || c || d',
            a=g.pure(KStr + ':Contains', SearchIn=bn_all27, Substring='wreck', bUseCase=False, bSearchFromEnd=False),
            b=g.pure(KStr + ':Contains', SearchIn=bn_all27, Substring='sunken', bUseCase=False, bSearchFromEnd=False),
            c=g.pure(KStr + ':Contains', SearchIn=bn_all27, Substring='lifeboat', bUseCase=False, bSearchFromEnd=False),
            d=g.pure(KStr + ':Contains', SearchIn=bn_all27, Substring='resupply', bUseCase=False, bSearchFromEnd=False))
        bz_27 = g.brk(g.pure('/Script/Engine.Actor:K2_GetActorLocation', self=el))['Z']
        g.IF(g.expr('hb && !bad && (z >= (WaterSurfaceZ - 260.0))', hb=has_b27, bad=is_bad27, z=bz_27), lambda: reg_boat75(el, i))
    g.FOREACH(sm_b27['OutActors'], scan_sm_boat27)
    g.call(GS + ':GetAllActorsWithTag', Tag='ResupplyBoat'); bt = N(g, g.cur.get_owning_node())
    def spawn_resup29(el, i):
        bb29 = g.call('/Script/Engine.Actor:GetActorBounds', _exec=False, self=el, bOnlyCollidingComponents=False)
        org29 = g.brk(bb29['Origin']); ext29 = g.brk(bb29['BoxExtent'])
        al29 = g.brk(g.pure('/Script/Engine.Actor:K2_GetActorLocation', self=el))
        use_o29 = g.expr('(ex > 10.0) || (ey > 10.0)', ex=ext29['X'], ey=ext29['Y'])
        rx29 = g.pure(KM + ':SelectFloat', A=org29['X'], B=al29['X'], bPickA=use_o29)
        ry29 = g.pure(KM + ':SelectFloat', A=org29['Y'], B=al29['Y'], bPickA=use_o29)
        rz29 = g.expr('WaterSurfaceZ - 20.0')
        bx29 = g.expr('min(480.0, max(240.0, e + 85.0))', e=ext29['X'])
        by29 = g.expr('min(420.0, max(200.0, e + 85.0))', e=ext29['Y'])
        rad29 = g.expr('min(480.0, max(260.0, max(ex, ey) + 90.0))', ex=ext29['X'], ey=ext29['Y'])
        b, tr = spawn(g, Bc, g.vec(rx29, ry29, rz29))
        bc29 = g.castout(g.cast(b['ReturnValue'], Bc, 'Actor', unreal.Actor))
        g.oset(bc29, 'BoatRadXY29', rad29, CP('BP_ResupplyBoat'))
        g.oset(bc29, 'WaterZ29', g.get('WaterSurfaceZ'), CP('BP_ResupplyBoat'))
        finish(g, b, tr)
        g.call('/Script/Engine.BoxComponent:SetBoxExtent', self=g.oget(bc29, 'Trigger', CP('BP_ResupplyBoat')), InBoxExtent=g.vec(bx29, by29, 130.0), bUpdateOverlaps=True)
    g.IF(g.expr('n > 0', n=g.pure(KA + ':Array_Length', TargetArray=g.get('BoatActors75'))),
         lambda: g.FOREACH(g.get('BoatActors75'), spawn_resup29),
         lambda: g.FOREACH(bt['OutActors'], spawn_resup29))
    g.IF(g.expr('n == 0', n=g.pure(KA + ':Array_Length', TargetArray=g.get('BoatActors75'))), lambda: g.FOREACH(bt['OutActors'], reg_boat75))
    # R29: Guarantee BP_FidRemainsSpawner exists on EVERY level so the bitten fins dropping animation ALWAYS plays on death!
    _rem_spw_cls = '/Game/Shark/Test29/Fidelity/BP/BP_FidRemainsSpawner.BP_FidRemainsSpawner_C'
    if eal.does_asset_exist(_rem_spw_cls.split('.')[0]):
        _ex_rem = g.call(GS + ':GetActorOfClass', ActorClass=_rem_spw_cls)['ReturnValue']
        def sp_rem29():
            tr_r29 = g.pure(KM + ':MakeTransform', Location=g.vec(0.0, 0.0, 0.0), Scale=g.vec(1.0, 1.0, 1.0))
            b_r29 = g.call(GS + ':BeginDeferredActorSpawnFromClass', ActorClass=_rem_spw_cls, SpawnTransform=tr_r29, CollisionHandlingOverride='AlwaysSpawn')
            g.call(GS + ':FinishSpawningActor', Actor=b_r29['ReturnValue'], SpawnTransform=tr_r29)
            g.call(KS + ':PrintString', InString='[deth29] spawned BP_FidRemainsSpawner for level', bPrintToScreen=False, bPrintToLog=True)
        g.IF(g.expr('!v', v=g.pure(KS + ':IsValid', Object=_ex_rem)), sp_rem29)
    g.call(GS + ':GetAllActorsOfClass', ActorClass=Sc.get_path_name()); sa_ = N(g, g.cur.get_owning_node())
    g.call(KS + ':PrintString', InString=g.pure(KStr + ':Concat_StrStr', A='[hunt] sharks spawned: ', B=g.pure(KStr + ':Conv_IntToString', InInt=g.pure(KA + ':Array_Length', TargetArray=sa_['OutActors']))), bPrintToScreen=False, bPrintToLog=True)
    # SharkKilled
    g = gm_kill
    g.set('Kills', g.expr('Kills + 1')); g.set('ScoreTotal', g.expr('ScoreTotal + s', s=g.entry('KScore')))
    g.set('KillLog', g.pure(KStr + ':Concat_StrStr', A=g.get('KillLog'), B=g.pure(KStr + ':Concat_StrStr', A=g.entry('KText'), B='\n')))
    def won(): g.call(CP('BP_SharkGameMode') + ':EndMission', Win=True, Reason=0)
    g.call(KS + ':PrintString', InString=g.pure(KStr + ':Concat_StrStr', A=g.pure(KStr + ':Concat_StrStr', A='[kill] ', B=g.pure(KStr + ':Conv_IntToString', InInt=g.get('Kills'))), B=g.pure(KStr + ':Concat_StrStr', A='/', B=g.pure(KStr + ':Conv_IntToString', InInt=g.get('KillsRequired')))), bPrintToScreen=False, bPrintToLog=True)
    g.IF(g.expr('(KillsRequired > 0) && (Kills >= KillsRequired) && (MatchState == 2)'), won)   # C1 career: KillsRequired 0 = quest mission
    # EndMission
    g = gm_end
    def doend():
        g.set('Success', g.entry('Win')); g.set('DeathReason', g.entry('Reason'))
        def w(): g.set('MatchState', 4); g.play(SND('gp_mission_accomplished'))
        def l(): g.set('MatchState', 5); g.play(SND('gp_mission_failed'))
        g.IF(g.entry('Win'), w, l)
        pc2 = g.pure(GS + ':GetPlayerController', PlayerIndex=0)
        g.set('bShowMouseCursor', True, '/Script/Engine.PlayerController', target=pc2)
        g.call('/Script/UMG.WidgetBlueprintLibrary:SetInputMode_GameAndUIEx', PlayerController=pc2, InMouseLockMode='DoNotLock', bHideCursorDuringCapture=False)   # menus: release the hunt's GameOnly mouse capture (it persists across OpenLevel)
        g.call(GS + ':SetGamePaused', bPaused=True)
    g.IF(g.expr('(MatchState == 2) && (!Dying || !w)', w=g.entry('Win')), doend)   # DETH19: no mission win once the diver is dead (linger: a spear in flight / quest area can no longer turn the death into a success)
    # C1 career: CareerArea(Kind) - 0 secret (bonus_area: gp_secret + "YOU HAVE FOUND A SECRET !", credited only on success), 1 quest_area (mission accomplished at once)
    g = gm_area
    def secret_():
        g.set('BonusFound', True); g.play(SND('gp_secret'))
        g.call(KS + ':PrintString', InString=cat(g, '[career] secret found mission ', i2s_(g.get('CareerIdx'))), bPrintToScreen=False, bPrintToLog=True)
        dc_ = g.cast(g.pure(GS + ':GetPlayerPawn', PlayerIndex=0), Dc, 'Actor', unreal.Actor)
        g.call(CP('BP_Diver') + ':ShowMsg', self=g.castout(dc_), Text='YOU HAVE FOUND A SECRET !', Secs=4.0)
    g.IF(g.expr('(Kind == 0) && !BonusFound && (MatchState == 2)', Kind=g.entry('Kind')), secret_)
    def quest_():
        g.set('QuestDone', True)
        g.call(KS + ':PrintString', InString=cat(g, '[career] quest reached mission ', i2s_(g.get('CareerIdx'))), bPrintToScreen=False, bPrintToLog=True)
        g.call(CP('BP_SharkGameMode') + ':EndMission', Win=True, Reason=0)
    g.IF(g.expr('(Kind == 1) && (MatchState == 2)', Kind=g.entry('Kind')), quest_)
    # BeginPlay
    g = evg(GMbp); g.event('ReceiveBeginPlay')
    g.IF(g.pure(GS + ':HasOption', Options=g.get('OptionsString'), InKey='diff'),
         lambda: g.set('Difficulty', g.pure(KStr + ':Conv_StringToDouble', InString=g.pure(GS + ':ParseOption', Options=g.get('OptionsString'), Key='diff'))))
    hasopt = g.pure(GS + ':HasOption', Options=g.get('OptionsString'), InKey='hunt')
    def menu():
        g.set('MatchState', 0)
        def rst_mpc_menu():
            for _pn, _pv in (('WorldBriK', 1.0), ('GroundTintR', 1.0), ('GroundTintG', 1.0), ('GroundTintB', 1.0), ('BoatBriK', 1.0), ('AboveRockBriK', 1.15), ('VegBriK', 1.0), ('SharkBriK', 1.0), ('FishBriK', 1.0), ('SnowK', 1.0), ('SnowBriK', 1.0), ('SnowSizeK', 1.0), ('TorchSnowK', 1.0), ('BeamK', 1.0), ('PlantSwayK', 1.0), ('SurfFogK', 0.0), ('TopClearK', 0.35), ('AbyssStartM', 14.0), ('AbyssGradStr', 0.75), ('SurfTintR', 1.0), ('SurfTintG', 1.0), ('SurfTintB', 1.0), ('BoatUnderBri', 1.35), ('OutSkyBri', 1.0), ('SurfBri', 1.0), ('UnderSurfTintR', 1.0), ('UnderSurfTintG', 1.0), ('UnderSurfTintB', 1.0)):
                g.call('/Script/Engine.KismetMaterialLibrary:SetScalarParameterValue', Collection=g.get('DevMPC'), ParameterName=_pn, ParameterValue=_pv)
        g.IF(g.pure(KS + ':IsValid', Object=g.get('DevMPC')), rst_mpc_menu)
        pc3 = g.pure(GS + ':GetPlayerController', PlayerIndex=0)
        g.set('bShowMouseCursor', True, '/Script/Engine.PlayerController', target=pc3)
        g.call('/Script/UMG.WidgetBlueprintLibrary:SetInputMode_GameAndUIEx', PlayerController=pc3, InMouseLockMode='DoNotLock', bHideCursorDuringCapture=False)   # menus: release the hunt's GameOnly mouse capture (it persists across OpenLevel)
        g.play(SND('menu_theme'), 0.6)
        # ambient life for the live menu (original map_ui fish herds; shark AI is gated on MatchState==2 so they just idle/swim)
        g.call(KS + ':Delay', Duration=1.5)  # spawn after load-frame sky capture (GPU-skin assert otherwise)
        g.call(GS + ':GetAllActorsWithTag', Tag='FishHerd'); fh = N(g, g.cur.get_owning_node())
        def each(el, i):
            loc = g.pure('/Script/Engine.Actor:K2_GetActorLocation', self=el)
            def inner(k):
                ru = g.pure(KM + ':RandomUnitVector')
                b, tr = spawn(g, Fc, g.vadd(loc, g.vmul(ru, 150.0))); finish(g, b, tr)
            g.FOR(1, g.get('FishPerHerd'), inner)
        g.FOREACH(fh['OutActors'], each)
        # one great white near the original flyby (Species from the GM's SharkTypes if set, else leave default)
        pst = g.call(GS + ':GetActorOfClass', ActorClass=unreal.PlayerStart.static_class().get_path_name())['ReturnValue']
        def mkshark():
            cm_ = g.pure(GS + ':GetPlayerCameraManager', PlayerIndex=0); cl_ = g.pure('/Script/Engine.PlayerCameraManager:GetCameraLocation', self=cm_)  # MENU71: the menu camera is the flyby mover, so the spawn is camera-relative
            cr71_ = g.pure('/Script/Engine.PlayerCameraManager:GetCameraRotation', self=cm_)
            b, tr = spawn(g, Sc, g.vadd(cl_, g.vadd(g.vmul(g.pure(KM + ':GetForwardVector', InRot=cr71_), 920.0), g.vec(0.0, 0.0, 165.0)))); sc = g.cast(b['ReturnValue'], Sc, 'Actor', unreal.Actor)   # R17: spawn high in open sunlit channel above rocks
            nt = g.pure(KA + ':Array_Length', TargetArray=g.get('SharkTypes'))
            def setsp():
                sp = g.pure(KA + ':Array_Get', TargetArray=g.get('SharkTypes'), Index=0)
                g.oset(g.castout(sc), 'Species', sp['Item'], CP('BP_Shark'))
            g.IF(g.expr('n > 0', n=nt), setsp)
            finish(g, b, tr)
            g.call(CP('BP_Shark') + ':InitSpecies', self=g.castout(sc))
            g.call('/Script/Engine.Actor:SetActorHiddenInGame', self=g.castout(sc), bNewHidden=False)   # R16: always visible on smooth open-water cinematic patrol!
            g.call('/Script/Engine.PrimitiveComponent:SetBoundsScale', self=g.oget(g.castout(sc), 'Mesh', CP('BP_Shark')), NewBoundsScale=8.0)
        # menu shark: spawned 1.0 s after load (well after load-frame sky capture, quick lively entrance!)
        g.call(KS + ':Delay', Duration=1.0)
        lvn_ = g.call(GS + ':GetCurrentLevelName', bRemovePrefixString=True)['ReturnValue']
        g.IF(g.expr('a && b', a=g.pure(KS + ':IsValid', Object=pst), b=g.pure(KStr + ':EqualEqual_StrStr', A=lvn_, B='L_MainMenu')), mkshark)   # only the main menu gets the cruising shark (a level opened without ?hunt must not start with a shark at 18 m)
    def hunt():
        g.call(KS + ':Delay', Duration=0.2)
        # original player_start is the diver's eye point: put the camera exactly there, facing the original yaw
        pst = g.call(GS + ':GetActorOfClass', ActorClass=unreal.PlayerStart.static_class().get_path_name())['ReturnValue']
        def place():
            pw_ = g.pure(GS + ':GetPlayerPawn', PlayerIndex=0)
            psl = g.brk(g.loc(pst))
            g.call('/Script/Engine.Actor:K2_SetActorLocation', self=pw_, NewLocation=g.vec(psl['X'], psl['Y'], g.expr('z - 31.0', z=psl['Z'])), bSweep=False, bTeleport=True)
            psr = g.pure(KM + ':BreakRotator', InRot=g.pure('/Script/Engine.Actor:K2_GetActorRotation', self=pst))
            g.call('/Script/Engine.Controller:SetControlRotation', self=g.pure(GS + ':GetPlayerController', PlayerIndex=0), NewRotation=g.pure(KM + ':MakeRotator', Roll=0.0, Pitch=psr['Pitch'], Yaw=psr['Yaw']))
        g.IF(g.pure(KS + ':IsValid', Object=pst), place)
        OPT = lambda k: g.pure(GS + ':ParseOption', Options=g.get('OptionsString'), Key=k)
        HAS = lambda k: g.pure(GS + ':HasOption', Options=g.get('OptionsString'), InKey=k)
        g.IF(HAS('w'), lambda: g.set('WeaponIndex', g.pure(KM + ':Clamp', Value=g.pure(KStr + ':Conv_StringToInt', InString=OPT('w')), Min=0, Max=g.pure(KM + ':Max', A=0, B=g.expr('n - 1', n=g.pure(KA + ':Array_Length', TargetArray=g.get('Weapons')))))))
        g.IF(HAS('tank'), lambda: g.set('TankSeconds', g.pure(KStr + ':Conv_StringToDouble', InString=OPT('tank'))))
        g.IF(HAS('o2'), lambda: g.set('O2ModSum', g.pure(KStr + ':Conv_StringToDouble', InString=OPT('o2'))))
        g.IF(HAS('spd'), lambda: g.set('SpeedModSum', g.pure(KStr + ':Conv_StringToDouble', InString=OPT('spd'))))
        g.IF(HAS('career'), lambda: g.set('CareerIdx', g.pure(KStr + ':Conv_StringToInt', InString=OPT('career'))))   # C1 career: mission 0..7 (HUD mission screen)
        # CAND75r9: Set EnhOn authoritatively BEFORE StartHunt so all Enhanced systems (Great White remake, giants, ecology, soundscapes, scuba, plankton) gate cleanly on GAME MODE = ENHANCED (default ON unless ?gm=0)!
        g.set('EnhOn', g.expr('!h || (m == 1)', h=HAS('gm'), m=g.pure(KStr + ':Conv_StringToInt', InString=OPT('gm'))))
        def enh19_():   # ENH19: Enhanced game mode dive (?gm=1 from the HUD start() only when SharkSave GameMode == 1) -> B-key tools actor (staged BP_EnhTools)
            tr_ = g.pure(KM + ':MakeTransform', Location=g.vec(0.0, 0.0, 0.0), Scale=g.vec(1, 1, 1))
            b_ = g.call(GS + ':BeginDeferredActorSpawnFromClass', ActorClass=g.get('EnhClass'), SpawnTransform=tr_, CollisionHandlingOverride='AlwaysSpawn')
            g.set('EnhTools', g.call(GS + ':FinishSpawningActor', Actor=b_['ReturnValue'], SpawnTransform=tr_)['ReturnValue'])
            g.call(KS + ':PrintString', InString='[enh] Enhanced dive - tools spawned', bPrintToScreen=False, bPrintToLog=True)
        g.IF(g.expr('EnhOn && v', v=g.pure(KS + ':IsValidClass', Class=g.get('EnhClass'))), enh19_)
        def reequip():
            c_ = g.cast(g.pure(GS + ':GetPlayerPawn', PlayerIndex=0), Dc)
            g.call(CP('BP_Diver') + ':Equip', self=g.castout(c_))
        g.IF(g.pure(KS + ':IsValid', Object=g.pure(GS + ':GetPlayerPawn', PlayerIndex=0)), reequip)
        # R17: Exact bug-coordinate camera replay hook (?qax=&?qay=&?qaz=&?qap=&?qaw=&?qal=1&?qafrz=1; zero effect during normal play!)
        def qa_replay17():
            pw_q = g.pure(GS + ':GetPlayerPawn', PlayerIndex=0)
            def do_qap():
                qx_ = g.pure(KStr + ':Conv_StringToDouble', InString=OPT('qax'))
                qy_ = g.pure(KStr + ':Conv_StringToDouble', InString=OPT('qay'))
                qz_ = g.pure(KStr + ':Conv_StringToDouble', InString=OPT('qaz'))
                qp_ = g.pure(KM + ':SelectFloat', A=g.pure(KStr + ':Conv_StringToDouble', InString=OPT('qap')), B=0.0, bPickA=HAS('qap'))
                qw_ = g.pure(KM + ':SelectFloat', A=g.pure(KStr + ':Conv_StringToDouble', InString=OPT('qaw')), B=0.0, bPickA=HAS('qaw'))
                g.call('/Script/Engine.Actor:K2_SetActorLocation', self=pw_q, NewLocation=g.vec(qx_, qy_, qz_), bSweep=False, bTeleport=True)
                g.call('/Script/Engine.Controller:SetControlRotation', self=g.pure(GS + ':GetPlayerController', PlayerIndex=0), NewRotation=g.pure(KM + ':MakeRotator', Roll=0.0, Pitch=qp_, Yaw=qw_))
                def qal_on():
                    c_ql = g.cast(pw_q, Dc)
                    g.IF(g.expr('!l', l=g.oget(g.castout(c_ql), 'LightOn', CP('BP_Diver'))), lambda: g.call(CP('BP_Diver') + ':ToggleLight', self=g.castout(c_ql)))
                g.IF(g.expr('a && (v == 1)', a=HAS('qal'), v=g.pure(KStr + ':Conv_StringToInt', InString=OPT('qal'))), qal_on)
                g.IF(HAS('qafrz'), lambda: (g.set('DevFreeze', True), g.set('DevGod', True)))
                g.call(KS + ':PrintString', InString=cat(g, '[QA_REPLAY] teleported to ', OPT('qax'), ',', OPT('qay'), ',', OPT('qaz'), ' rot ', OPT('qap'), ',', OPT('qaw')), bPrintToScreen=False, bPrintToLog=True)
            g.IF(g.pure(KS + ':IsValid', Object=pw_q), do_qap)
        g.IF(g.expr('a && b && c', a=HAS('qax'), b=HAS('qay'), c=HAS('qaz')), qa_replay17)
        # R19 optional QA overrides for Jaws vertical ambush probability/cooldown/open-roam
        g.IF(HAS('jawsp'), lambda: g.set('JawsProb19', g.pure(KStr + ':Conv_StringToDouble', InString=OPT('jawsp'))))
        g.IF(HAS('jawscd'), lambda: g.set('JawsCD19', g.pure(KStr + ':Conv_StringToDouble', InString=OPT('jawscd'))))
        g.IF(HAS('nor19'), lambda: g.set('OpenRoam36', 0.0))
        # S25 F3: original career florida_platform = diver profile diver_with_flash (always-on flash_light) -> dive light starts ON there (divelight.json start_on_career); the key still toggles it
        for ci_ in DL25.cfg().get('start_on_career', []):
            def flon_():
                c_ = g.cast(g.pure(GS + ':GetPlayerPawn', PlayerIndex=0), Dc)
                g.IF(g.expr('!l', l=g.oget(g.castout(c_), 'LightOn', CP('BP_Diver'))), lambda: (g.call(CP('BP_Diver') + ':ToggleLight', self=g.castout(c_)), g.call(KS + ':PrintString', InString='[light] career start: on (original diver_with_flash)', bPrintToScreen=False, bPrintToLog=True)))
            g.IF(g.expr('(CareerIdx == %d) && v' % int(ci_), v=g.pure(KS + ':IsValid', Object=g.pure(GS + ':GetPlayerPawn', PlayerIndex=0))), flon_)
        # SP30 sharkpick (author): random shark count + species allow list for RANDOM missions (HUD start() adds ?srnd=1?smin=?smax=?sden= from SharkSave).
        #  Never in career (CareerIdx >= 0) or mod missions (?mod). Map allow bits = SpBaseAllow | SpMapAllow[L_<Name>] (shark_rules.json: Megalodon only on its maps),
        #  minus the player's SharkDeny bits (?sden). 24 equal-weight draws (species uniform, then variant uniform) replace SharkTypes; empty allow -> map's own SharkTypes kept.
        def _sp30():
            g.set('SpRandom', True)
            g.call(KA + ':Array_Clear', TargetArray=g.get('SpPinTypes31'))
            lv30_ = g.call(GS + ':GetCurrentLevelName', bRemovePrefixString=True)['ReturnValue']
            mi30_ = g.pure(KA + ':Array_Find', TargetArray=g.get('SpMapKeys'), ItemToFind=lv30_)
            # SP30+R36 (v1.0.6 [14]/R3): Enforce shark_rules.json map allowlist (Megalodon ONLY on deep/open-water maps: L_Mystery, L_CrackCanyon, L_HawaiiWreck)
            g.set('SpEff', g.get('SpBaseAllow'))
            g.IF(g.expr('i >= 0', i=mi30_), lambda: g.set('SpEff', g.pure(KM + ':Or_IntInt', A=g.get('SpEff'), B=g.pure(KA + ':Array_Get', TargetArray=g.get('SpMapAllow'), Index=mi30_)['Item'])))
            g.IF(HAS('sden'), lambda: g.set('SpEff', g.pure(KM + ':And_IntInt', A=g.get('SpEff'), B=g.pure(KM + ':Not_Int', A=g.pure(KStr + ':Conv_StringToInt', InString=OPT('sden'))))))
            g.IF(HAS('smin'), lambda: g.set('MinSharks', g.pure(KM + ':Clamp', Value=g.pure(KStr + ':Conv_StringToInt', InString=OPT('smin')), Min=1, Max=8)))
            g.IF(HAS('smax'), lambda: g.set('MaxSharks', g.pure(KM + ':Clamp', Value=g.pure(KStr + ':Conv_StringToInt', InString=OPT('smax')), Min=1, Max=8)))
            g.set('MinSharks', g.pure(KM + ':Clamp', Value=g.get('MinSharks'), Min=1, Max=8)); g.set('MaxSharks', g.pure(KM + ':Clamp', Value=g.pure(KM + ':Max', A=g.get('MaxSharks'), B=g.get('MinSharks')), Min=1, Max=8))
            g.call(KA + ':Array_Clear', TargetArray=g.get('SpAllowIdx'))
            for b30_ in range(len(SP30_UI)):
                def _ad30(b30_=b30_):
                    g.set('SpS', b30_); g.call(KA + ':Array_Add', TargetArray=g.get('SpAllowIdx'), NewItem=g.get('SpS'))
                g.IF(g.expr('(x != 0) && (n > %d)' % b30_, x=g.pure(KM + ':And_IntInt', A=g.get('SpEff'), B=1 << b30_), n=g.pure(KA + ':Array_Length', TargetArray=g.get('SpCnt'))), _ad30)
            def _parse_sqty31():
                qs31_ = g.pure(KStr + ':ParseIntoArray', SourceString=OPT('sqty'), Delimiter='+', CullEmptyStrings=True)
                def _each_q31(el, qi):
                    qv_ = g.pure(KStr + ':Conv_StringToInt', InString=el)
                    def _push_q31():
                        # Check species allowed via SpAllowIdx membership (safe dynamic index, no bitshift needed!)
                        in_all_ = g.pure(KA + ':Array_Contains', TargetArray=g.get('SpAllowIdx'), ItemToFind=qi)
                        def _add_pins():
                            f31_ = g.pure(KA + ':Array_Get', TargetArray=g.get('SpFirst'), Index=qi)['Item']
                            c31_ = g.pure(KA + ':Array_Get', TargetArray=g.get('SpCnt'), Index=qi)['Item']
                            def _one_pin(pk):
                                def _do_pin():
                                    ix31_ = g.expr('a + b', a=f31_, b=g.pure(KM + ':RandomIntegerInRange', Min=0, Max=g.expr('max(0, c - 1)', c=c31_)))
                                    g.call(KA + ':Array_Add', TargetArray=g.get('SpPinTypes31'), NewItem=g.pure(KA + ':Array_Get', TargetArray=g.get('SpPool'), Index=ix31_)['Item'])
                                g.IF(g.expr('lp < MaxSharks', lp=g.pure(KA + ':Array_Length', TargetArray=g.get('SpPinTypes31'))), _do_pin)
                            g.IF(g.expr('c > 0', c=c31_), lambda: g.FOR(1, g.pure(KM + ':Clamp', Value=qv_, Min=1, Max=g.get('MaxSharks')), _one_pin))
                        g.IF(in_all_, _add_pins)
                    g.IF(g.expr('(q > 0) && (qi >= 0) && (qi < 9)', q=qv_, qi=qi), _push_q31)
                g.FOREACH(qs31_, _each_q31)
            g.IF(HAS('sqty'), _parse_sqty31)
            na30_ = g.pure(KA + ':Array_Length', TargetArray=g.get('SpAllowIdx'))
            def _fill30():
                g.call(KA + ':Array_Clear', TargetArray=g.get('SharkTypes'))
                def _dr30(k):
                    g.set('SpS', g.pure(KA + ':Array_Get', TargetArray=g.get('SpAllowIdx'), Index=g.pure(KM + ':RandomIntegerInRange', Min=0, Max=g.expr('n - 1', n=na30_)))['Item'])
                    f30_ = g.pure(KA + ':Array_Get', TargetArray=g.get('SpFirst'), Index=g.get('SpS'))['Item']
                    c30_ = g.pure(KA + ':Array_Get', TargetArray=g.get('SpCnt'), Index=g.get('SpS'))['Item']
                    ix30_ = g.expr('a + b', a=f30_, b=g.pure(KM + ':RandomIntegerInRange', Min=0, Max=g.expr('c - 1', c=c30_)))
                    g.call(KA + ':Array_Add', TargetArray=g.get('SharkTypes'), NewItem=g.pure(KA + ':Array_Get', TargetArray=g.get('SpPool'), Index=ix30_)['Item'])
                g.FOR(1, 24, _dr30)
            g.IF(g.expr('n > 0', n=na30_), _fill30, lambda: g.call(KS + ':PrintString', InString='[sharkpick] EMPTY allow list -> map original SharkTypes kept', bPrintToScreen=False, bPrintToLog=True))
            g.call(KS + ':PrintString', InString=cat(g, '[sharkpick] random lvl=', lv30_, ' mapi=', g.pure(KStr + ':Conv_IntToString', InInt=mi30_), ' eff=', g.pure(KStr + ':Conv_IntToString', InInt=g.get('SpEff')),
                   ' species=', g.pure(KStr + ':Conv_IntToString', InInt=na30_), ' pinned=', g.pure(KStr + ':Conv_IntToString', InInt=g.pure(KA + ':Array_Length', TargetArray=g.get('SpPinTypes31'))),
                   ' count=', g.pure(KStr + ':Conv_IntToString', InInt=g.get('MinSharks')), '-', g.pure(KStr + ':Conv_IntToString', InInt=g.get('MaxSharks'))), bPrintToScreen=False, bPrintToLog=True)
        g.IF(g.expr('a && (v == 1) && (c < 0) && !m', a=HAS('srnd'), v=g.pure(KStr + ':Conv_StringToInt', InString=OPT('srnd')), c=g.get('CareerIdx'), m=HAS('mod')), _sp30,
             lambda: g.call(KS + ':PrintString', InString=cat(g, '[sharkpick] off career=', g.pure(KStr + ':Conv_IntToString', InInt=g.get('CareerIdx')), ' types=', g.pure(KStr + ':Conv_IntToString', InInt=g.pure(KA + ':Array_Length', TargetArray=g.get('SharkTypes'))),
                                    ' count=', g.pure(KStr + ':Conv_IntToString', InInt=g.get('MinSharks')), '-', g.pure(KStr + ':Conv_IntToString', InInt=g.get('MaxSharks'))), bPrintToScreen=False, bPrintToLog=True))
        # fix36 mods: level variant overrides (sh = ModSharkPool indices joined by '+', mxs = max sharks, fogm/fogk = fog material index / density scale)
        def _m_sh():
            g.call(KA + ':Array_Clear', TargetArray=g.get('SharkTypes'))
            pr_ = g.pure(KStr + ':ParseIntoArray', SourceString=OPT('sh'), Delimiter='+', CullEmptyStrings=True)
            g.FOREACH(pr_, lambda el, i: g.call(KA + ':Array_Add', TargetArray=g.get('SharkTypes'), NewItem=g.pure(KA + ':Array_Get', TargetArray=g.get('ModSharkPool'), Index=g.pure(KStr + ':Conv_StringToInt', InString=el))['Item']))
        g.IF(HAS('sh'), _m_sh)
        def _m_mx():
            g.set('MaxSharks', g.pure(KStr + ':Conv_StringToInt', InString=OPT('mxs'))); g.set('MinSharks', g.pure(KM + ':Min', A=g.get('MinSharks'), B=g.get('MaxSharks')))
        g.IF(HAS('mxs'), _m_mx)
        def _m_fog():
            par_ = g.pure(KA + ':Array_Get', TargetArray=g.get('ModFogMats'), Index=g.pure(KStr + ':Conv_StringToInt', InString=OPT('fogm')))['Item']
            k_ = g.pure(KStr + ':Conv_StringToDouble', InString=OPT('fogk'))
            g.set('ModMID', g.call('/Script/Engine.KismetMaterialLibrary:CreateDynamicMaterialInstance', Parent=par_)['ReturnValue'])
            for pn_ in ('FogRhoPerM', 'MurkPerM'):
                v_ = g.call('/Script/Engine.MaterialInstanceDynamic:K2_GetScalarParameterValue', self=g.get('ModMID'), ParameterName=pn_)['ReturnValue']   # PRUNE60: was pure (pruned -> read 0)
                g.call('/Script/Engine.MaterialInstanceDynamic:SetScalarParameterValue', self=g.get('ModMID'), ParameterName=pn_, Value=g.expr('a * b', a=v_, b=k_))
            g.call(GS + ':GetAllActorsOfClass', ActorClass=unreal.PostProcessVolume.static_class().get_path_name()); pp_ = N(g, g.cur.get_owning_node())
            def each_(el, i):
                c_ = g.cast(el, unreal.PostProcessVolume.static_class(), 'Actor', unreal.Actor)
                g.call('/Script/Engine.PostProcessVolume:AddOrUpdateBlendable', self=g.castout(c_), InBlendableObject=par_, InWeight=0.0)
                g.call('/Script/Engine.PostProcessVolume:AddOrUpdateBlendable', self=g.castout(c_), InBlendableObject=g.get('ModMID'), InWeight=1.0)
            g.FOREACH(pp_['OutActors'], each_)
            g.call(KS + ':PrintString', InString=cat(g, '[mods] fog scale ', OPT('fogk')), bPrintToScreen=False, bPrintToLog=True)
        g.IF(g.expr('a && b', a=HAS('fogm'), b=HAS('fogk')), _m_fog)
        g.IF(HAS('mod'), lambda: g.call(KS + ':PrintString', InString=cat(g, '[mods] hunt ', OPT('mod'), ' sharks=', g.pure(KStr + ':Conv_IntToString', InInt=g.pure(KA + ':Array_Length', TargetArray=g.get('SharkTypes'))), ' max=', g.pure(KStr + ':Conv_IntToString', InInt=g.get('MaxSharks'))), bPrintToScreen=False, bPrintToLog=True))
        g.call(CP('BP_SharkGameMode') + ':DevInit')
        g.call(CP('BP_SharkGameMode') + ':StartHunt')
        def autoshot():
            # automated smoke test (?shot): log the start, take one offscreen screenshot, quit
            g.call(KS + ':Delay', Duration=1.0)
            pw = g.pure(GS + ':GetPlayerPawn', PlayerIndex=0)
            pl = g.loc(pw); plb = g.brk(pl)
            rot = g.pure(KM + ':BreakRotator', InRot=g.pure('/Script/Engine.Pawn:GetControlRotation', self=pw))
            up = g.call(KS + ':LineTraceSingle', Start=pl, End=g.vec(plb['X'], plb['Y'], g.expr('w + 50.0', w=g.get('WaterSurfaceZ'))), TraceChannel='TraceTypeQuery1', bTraceComplex=True, DrawDebugType='None', bIgnoreSelf=True)
            dn = g.call(KS + ':LineTraceSingle', Start=pl, End=g.vec(plb['X'], plb['Y'], g.expr('z - 20000.0', z=plb['Z'])), TraceChannel='TraceTypeQuery1', bTraceComplex=True, DrawDebugType='None', bIgnoreSelf=True)
            dnb = g.pure('/Script/Engine.GameplayStatics:BreakHitResult', Hit=dn['OutHit'])
            upb = g.pure('/Script/Engine.GameplayStatics:BreakHitResult', Hit=up['OutHit'])
            txt = cat(g, '[start] loc=', g.pure(KStr + ':Conv_VectorToString', InVec=pl), ' yaw=', g.pure(KStr + ':Conv_DoubleToString', InDouble=rot['Yaw']),
                      ' waterZ=', g.pure(KStr + ':Conv_DoubleToString', InDouble=g.get('WaterSurfaceZ')),
                      ' blockedAbove=', g.pure(KStr + ':Conv_BoolToString', InBool=up['ReturnValue']), ' aboveHitZ=', g.pure(KStr + ':Conv_DoubleToString', InDouble=g.brk(upb['Location'])['Z']),
                      ' floorZ=', g.pure(KStr + ':Conv_DoubleToString', InDouble=g.brk(dnb['Location'])['Z']), ' floorHit=', g.pure(KStr + ':Conv_BoolToString', InBool=dn['ReturnValue']))
            g.call(KS + ':PrintString', InString=txt, bPrintToScreen=False, bPrintToLog=True)
            g.call(KS + ':Delay', Duration=12.0)
            g.call(KS + ':ExecuteConsoleCommand', Command='HighResShot 1')
            g.call(KS + ':Delay', Duration=4.0)
            g.call(KS + ':PrintString', InString='[shot] done', bPrintToScreen=False, bPrintToLog=True)
            g.call(KS + ':QuitGame', SpecificPlayer=g.pure(GS + ':GetPlayerController', PlayerIndex=0), QuitPreference='Quit', bIgnorePlatformRestrictions=True)
        g.IF(g.pure(GS + ':HasOption', Options=g.get('OptionsString'), InKey='shot'), autoshot)
    g.IF(g.expr('StartInMenu && !h', h=hasopt), menu, hunt)
    # always spawn the diver at the original start even if its capsule touches the terrain (original starts are eye points)
    try:
        r_ = BEL.add_function_override(GMbp, 'SpawnDefaultPawnAtTransform')
        ge_ = BGE.get_graph_editor_by_name(GMbp, 'SpawnDefaultPawnAtTransform')
        g = G(GMbp, ge_); g.cur = ge_.find_graph_entry_pin()
        ent = N(g, ge_.find_graph_entry_pin().get_owning_node())
        for n_ in ge_.list_all_nodes():
            if n_.get_class().get_name() not in ('K2Node_FunctionEntry',): ge_.remove_nodes([n_])
        tr_ = ent['SpawnTransform']
        bsp = g.call(GS + ':BeginDeferredActorSpawnFromClass', ActorClass=Dc.get_path_name(), SpawnTransform=tr_, CollisionHandlingOverride='AlwaysSpawn')
        fin = g.call(GS + ':FinishSpawningActor', Actor=bsp['ReturnValue'], SpawnTransform=tr_)
        cp_ = g.cast(fin['ReturnValue'], unreal.Pawn.static_class(), 'Actor', unreal.Actor)
        g.ret(ReturnValue=g.castout(cp_))
    except Exception:
        log('SPAWN OVERRIDE FAIL', traceback.format_exc())
    # CAND75r4: GM ReceiveTick — smooth, zero-glitch buoyant wave-rocking for floating boats (shader Bob=0, bTeleport=True, realistic pitch/roll!)
    g = evg(GMbp); ev_gm = g.event('ReceiveTick')
    def rock_boats75():
        tm_ = g.now()
        def one_boat75(el, idx):
            def do_rock75():
                bl_ = g.brk(g.pure(KA + ':Array_Get', TargetArray=g.get('BoatBaseLoc75'), Index=idx)['Item'])
                br_ = g.pure(KM + ':BreakRotator', InRot=g.pure(KA + ':Array_Get', TargetArray=g.get('BoatBaseRot75'), Index=idx)['Item'])
                fx_ = g.pure(KM + ':DegCos', A=br_['Yaw']); fy_ = g.pure(KM + ':DegSin', A=br_['Yaw'])
                rx_ = g.expr('0.0 - fy', fy=fy_); ry_ = fx_
                # Smooth 3-wave ocean height synced to WaveAmp75/WaveLen75/WaveSpd75 (clamped realistic wave amp <= 16 cm!)
                amp_c = g.pure(KM + ':FClamp', Value=g.get('WaveAmp75'), Min=4.0, Max=16.0)
                def gwh(px, py):
                    k0 = g.expr('6.2831853 / max(600.0, WaveLen75)')
                    k1 = g.expr('6.2831853 / max(400.0, WaveLen75 * 0.62)')
                    k2 = g.expr('6.2831853 / max(280.0, WaveLen75 * 0.37)')
                    w0 = g.pure(KM + ':Sqrt', A=g.expr('981.0 * k', k=k0))
                    w1 = g.pure(KM + ':Sqrt', A=g.expr('981.0 * k', k=k1))
                    w2 = g.pure(KM + ':Sqrt', A=g.expr('981.0 * k', k=k2))
                    return g.expr('a * (sin(k0 * (0.97014 * px + 0.24254 * py) - w0 * WaveSpd75 * t) + 0.42 * sin(k1 * (0.54325 * px + 0.83957 * py) - w1 * WaveSpd75 * t) + 0.18 * sin(k2 * ((0.0 - 0.33035) * px + 0.94386 * py) - w2 * WaveSpd75 * t))',
                                  a=amp_c, px=px, py=py, k0=k0, k1=k1, k2=k2, w0=w0, w1=w1, w2=w2, t=tm_)
                h_bow = gwh(g.expr('x + 220.0 * fx', x=bl_['X'], fx=fx_), g.expr('y + 220.0 * fy', y=bl_['Y'], fy=fy_))
                h_stn = gwh(g.expr('x - 220.0 * fx', x=bl_['X'], fx=fx_), g.expr('y - 220.0 * fy', y=bl_['Y'], fy=fy_))
                h_prt = gwh(g.expr('x + 140.0 * rx', x=bl_['X'], rx=rx_), g.expr('y + 140.0 * ry', y=bl_['Y'], ry=ry_))
                h_stb = gwh(g.expr('x - 140.0 * rx', x=bl_['X'], rx=rx_), g.expr('y - 140.0 * ry', y=bl_['Y'], ry=ry_))
                heave_ = g.expr('0.14 * (a + b + c + d) + 3.2 * sin(t * 1.05 + x * 0.003)', a=h_bow, b=h_stn, c=h_prt, d=h_stb, t=tm_, x=bl_['X'])
                dpit_ = g.pure(KM + ':FClamp', Value=g.expr('(a - b) * 0.085 + 1.1 * sin(t * 0.85 + x * 0.002)', a=h_bow, b=h_stn, t=tm_, x=bl_['X']), Min=-4.0, Max=4.0)
                drol_ = g.pure(KM + ':FClamp', Value=g.expr('(b - a) * 0.14 + 1.8 * cos(t * 0.72 + y * 0.003)', a=h_prt, b=h_stb, t=tm_, y=bl_['Y']), Min=-5.5, Max=5.5)
                nloc_ = g.vec(bl_['X'], bl_['Y'], g.expr('z + h', z=bl_['Z'], h=heave_))
                nrot_ = g.pure(KM + ':MakeRotator', Roll=g.expr('r + dr', r=br_['Roll'], dr=drol_), Pitch=g.expr('p + dp', p=br_['Pitch'], dp=dpit_), Yaw=br_['Yaw'])
                g.call('/Script/Engine.Actor:K2_SetActorLocationAndRotation', self=el, NewLocation=nloc_, NewRotation=nrot_, bSweep=False, bTeleport=True)
            g.IF(g.pure(KS + ':IsValid', Object=el), do_rock75)
        g.FOREACH(g.get('BoatActors75'), one_boat75)
    g.IF(g.expr('(BoatWaveOn75 > 0.5) && (n > 0)', n=g.pure(KA + ':Array_Length', TargetArray=g.get('BoatActors75'))), rock_boats75)
    # R20: Biome-Specific Underwater Soundscapes (Enhanced mode ONLY, underwater only; NO whale-moan hull groan on non-whale maps!)
    def amb_tick9():
        g.set('AmbNext75', g.expr('t + 18.0 + 14.0 * r', t=g.now(), r=g.pure(KM + ':RandomFloat')))
        pw_a9 = g.pure(GS + ':GetPlayerPawn', PlayerIndex=0)
        def play_amb9():
            dc_a9 = g.cast(pw_a9, Dc, 'Actor', unreal.Actor)
            def uw_amb9():
                g.IF(g.expr('AmbKind75 == 0'), lambda: g.play(SND('cand75_amb_reef_crackle'), 0.28))
                g.IF(g.expr('AmbKind75 == 1'), lambda: g.play(SND('cand75_amb_abyss_rumble'), 0.22))
                g.IF(g.expr('AmbKind75 == 3'), lambda: g.play(SND('cand75_amb_abyss_rumble'), 0.32))
            g.IF(g.expr('!ab', ab=g.oget(g.castout(dc_a9), 'CamAbove', CP('BP_Diver'))), uw_amb9)
        g.IF(g.pure(KS + ':IsValid', Object=pw_a9), play_amb9)
    g.IF(g.expr('(MatchState == 2) && EnhOn && (t >= AmbNext75)', t=g.now()), amb_tick9)
    # R20: Rare distant whale calls — STRICTLY ONLY on maps where live whales actually exist, every 55-100s, underwater only!
    def whale_tick20():
        g.set('WhaleNext75', g.expr('t + 55.0 + 45.0 * r', t=g.now(), r=g.pure(KM + ':RandomFloat')))
        pw_w20 = g.pure(GS + ':GetPlayerPawn', PlayerIndex=0)
        def play_whale20():
            dc_w20 = g.cast(pw_w20, Dc, 'Actor', unreal.Actor)
            g.IF(g.expr('!ab', ab=g.oget(g.castout(dc_w20), 'CamAbove', CP('BP_Diver'))),
                 lambda: g.play(SND('cand75_amb_whale_song'), 0.24))
        g.IF(g.pure(KS + ':IsValid', Object=pw_w20), play_whale20)
    g.IF(g.expr('(MatchState == 2) && HasWhale75 && (t >= WhaleNext75)', t=g.now()), whale_tick20)
    # R18: ABOVE WATER vs BELOW WATER 32-PARAM PAUSED DEV STUDIO (DevTuneV6_) + VEG BRIGHTNESS + LOWER GROUND BRI!
    # Tab 0 (1:ABOVE):    0 TopOceanBri(AirSkyExposure), 1 TopWaterClear(TopClearK), 2 WaveHeight(WaveAmpCm), 3 BoatBri(BoatBriK), 4 Land/Rock(AboveRockBriK), 5 SunBri, 6 SkyFill, 7 ScreenGamma
    # Tab 1 (2:BELOW):    8 UWFogBri, 9 UWFogR, 10 UWFogG, 11 UWFogB, 12 DeepRatio, 13 UWFogVisM(FogEndM), 14 DepthDarken, 15 UWSurfBri(SurfWindow)
    # Tab 2 (3:UW WORLD): 16 UWGroundBri(WorldBriK), 17 UWGroundTintR, 18 UWGroundTintG, 19 UWGroundTintB, 20 UWVegBri(VegBriK), 21 SharkBri(SharkBriK), 22 Caustics(CausGlobal), 23 PlantSway(PlantSwayK)
    # Tab 3 (4:UW FX):    24 UWSurfRefl(SurfTIR), 25 UWSurfFog(SurfFogK), 26 WaterDistort(RefractK+Scat), 27 SnowDensity(SnowK), 28 SnowBright(SnowBriK), 29 SnowSize(SnowSizeK), 30 TorchPower, 31 TorchBeam/Snow(BeamK+TorchSnowK)
    g = gm_dapp
    def do_dapp():
        dv_ = lambda i: g.pure(KA + ':Array_Get', TargetArray=g.get('DevVals'), Index=i)['Item']
        fb_ = dv_(8); fr_ = dv_(9); fg_ = dv_(10); fbl_ = dv_(11); dr_ = dv_(12)
        sh_ = g.pure(KM + ':MakeColor', R=g.expr('a * b', a=fr_, b=fb_), G=g.expr('a * b', a=fg_, b=fb_), B=g.expr('a * b', a=fbl_, b=fb_), A=1.0)
        dp_ = g.pure(KM + ':MakeColor', R=g.expr('a * b * c', a=fr_, b=fb_, c=dr_), G=g.expr('a * b * c', a=fg_, b=fb_, c=dr_), B=g.expr('a * b * c', a=fbl_, b=fb_, c=dr_), A=1.0)
        def app_pp():
            g.call('/Script/Engine.MaterialInstanceDynamic:SetVectorParameterValue', self=g.get('DevPPMid'), ParameterName='MurkShallow', Value=sh_)
            g.call('/Script/Engine.MaterialInstanceDynamic:SetVectorParameterValue', self=g.get('DevPPMid'), ParameterName='MurkDeep', Value=dp_)
            for idx_, pn_ in (
                (2, 'WaveAmpCm'), (13, 'FogEndM'), (14, 'DepthDarkenPerM'),
                (22, 'CausGlobal'), (26, 'RefractK'),
            ):
                g.call('/Script/Engine.MaterialInstanceDynamic:SetScalarParameterValue', self=g.get('DevPPMid'), ParameterName=pn_, Value=dv_(idx_))
            g.call('/Script/Engine.MaterialInstanceDynamic:SetScalarParameterValue', self=g.get('DevPPMid'), ParameterName='CamDarkPerM', Value=g.expr('d * 0.45', d=dv_(14)))
        g.IF(g.pure(KS + ':IsValid', Object=g.get('DevPPMid')), app_pp)
        def app_sf():
            g.call('/Script/Engine.MaterialInstanceDynamic:SetVectorParameterValue', self=g.get('DevSFMid'), ParameterName='MurkShallow', Value=sh_)
            g.call('/Script/Engine.MaterialInstanceDynamic:SetVectorParameterValue', self=g.get('DevSFMid'), ParameterName='MurkDeep', Value=dp_)
            for idx_, pn_ in (
                (2, 'WaveAmpCm'), (13, 'FogEndM'), (15, 'SurfWindow'), (24, 'SurfTIR'),
            ):
                g.call('/Script/Engine.MaterialInstanceDynamic:SetScalarParameterValue', self=g.get('DevSFMid'), ParameterName=pn_, Value=dv_(idx_))
        g.IF(g.pure(KS + ':IsValid', Object=g.get('DevSFMid')), app_sf)
        def app_top():
            g.call('/Script/Engine.MaterialInstanceDynamic:SetScalarParameterValue', self=g.get('DevTopMid'), ParameterName='AirSkyExposure', Value=dv_(0))
            g.call('/Script/Engine.MaterialInstanceDynamic:SetScalarParameterValue', self=g.get('DevTopMid'), ParameterName='WaveAmpCm', Value=dv_(2))
        g.IF(g.pure(KS + ':IsValid', Object=g.get('DevTopMid')), app_top)
        def app_scat():
            g.call('/Script/Engine.MaterialInstanceDynamic:SetScalarParameterValue', self=g.get('DevScatMid'), ParameterName='RipK', Value=g.expr('d * 0.008', d=dv_(26)))
            g.call('/Script/Engine.MaterialInstanceDynamic:SetScalarParameterValue', self=g.get('DevScatMid'), ParameterName='Wave', Value=g.expr('d * 1.6', d=dv_(26)))
            g.call('/Script/Engine.MaterialInstanceDynamic:SetScalarParameterValue', self=g.get('DevScatMid'), ParameterName='FogEndM', Value=dv_(13))
        g.IF(g.pure(KS + ':IsValid', Object=g.get('DevScatMid')), app_scat)
        g.IF(g.pure(KS + ':IsValid', Object=g.get('DevSun')), lambda: g.call('/Script/Engine.LightComponent:SetIntensity', self=g.get('DevSun'), NewIntensity=dv_(5)))
        g.IF(g.pure(KS + ':IsValid', Object=g.get('DevSky')), lambda: g.call('/Script/Engine.SkyLightComponent:SetIntensity', self=g.get('DevSky'), NewIntensity=dv_(6)))
        g.set('WaveAmp75', dv_(2))
        def app_mpc_gm():
            mp_ = g.get('DevMPC')
            for idx_, pn_ in (
                (1, 'TopClearK'), (3, 'BoatBriK'), (4, 'AboveRockBriK'),
                (16, 'WorldBriK'), (17, 'GroundTintR'), (18, 'GroundTintG'), (19, 'GroundTintB'), (20, 'VegBriK'), (21, 'SharkBriK'), (23, 'PlantSwayK'),
                (25, 'SurfFogK'), (27, 'SnowK'), (28, 'SnowBriK'), (29, 'SnowSizeK'), (31, 'BeamK'), (31, 'TorchSnowK'),
                (32, 'AbyssStartM'), (33, 'AbyssGradStr'), (34, 'SurfTintR'), (35, 'SurfTintG'), (36, 'SurfTintB'), (37, 'BoatUnderBri'), (38, 'OutSkyBri'), (39, 'SurfBri'),
                (40, 'UnderSurfTintR'), (41, 'UnderSurfTintG'), (42, 'UnderSurfTintB'), (43, 'FishBriK'),
            ):
                g.call('/Script/Engine.KismetMaterialLibrary:SetScalarParameterValue', Collection=mp_, ParameterName=pn_, ParameterValue=dv_(idx_))
        g.IF(g.pure(KS + ':IsValid', Object=g.get('DevMPC')), app_mpc_gm)
        pw_d = g.pure(GS + ':GetPlayerPawn', PlayerIndex=0)
        def app_diver():
            dc_ = g.cast(pw_d, Dc, 'Actor', unreal.Actor)
            dobj_ = g.castout(dc_)
            dl_ = g.oget(dobj_, 'DiveLight', CP('BP_Diver'))
            g.IF(g.pure(KS + ':IsValid', Object=dl_), lambda: g.call('/Script/Engine.LightComponent:SetIntensity', self=dl_, NewIntensity=dv_(30)))
        g.IF(g.pure(KS + ':IsValid', Object=pw_d), app_diver)
        g.call(KS + ':ExecuteConsoleCommand', Command=cat(g, 'gamma ', g.pure(KStr + ':Conv_DoubleToString', InDouble=g.expr('gv * 2.2', gv=dv_(7)))), SpecificPlayer=g.pure(GS + ':GetPlayerController', PlayerIndex=0))
    g.IF(g.expr('DevReady && (q_n >= 44)', q_n=g.pure(KA + ':Array_Length', TargetArray=g.get('DevVals'))), do_dapp)

    g = gm_dinit
    g.set('DevReady', False)
    g.set('DevLvl', g.call(GS + ':GetCurrentLevelName', bRemovePrefixString=True)['ReturnValue'])
    # Always reset MPC_DiveLight to clean R27 defaults on level load (preserves Settings gamma!)
    def rst_mpc_init():
        for _pn, _pv in (('WorldBriK', 1.0), ('GroundTintR', 1.0), ('GroundTintG', 1.0), ('GroundTintB', 1.0), ('BoatBriK', 1.0), ('AboveRockBriK', 1.15), ('VegBriK', 1.0), ('SharkBriK', 1.0), ('FishBriK', 1.0), ('SnowK', 1.0), ('SnowBriK', 1.0), ('SnowSizeK', 1.0), ('TorchSnowK', 1.0), ('BeamK', 1.0), ('PlantSwayK', 1.0), ('SurfFogK', 0.0), ('TopClearK', 0.35), ('AbyssStartM', 14.0), ('AbyssGradStr', 0.75), ('SurfTintR', 1.0), ('SurfTintG', 1.0), ('SurfTintB', 1.0), ('BoatUnderBri', 1.35), ('OutSkyBri', 1.0), ('SurfBri', 1.0), ('UnderSurfTintR', 1.0), ('UnderSurfTintG', 1.0), ('UnderSurfTintB', 1.0)):
            g.call('/Script/Engine.KismetMaterialLibrary:SetScalarParameterValue', Collection=g.get('DevMPC'), ParameterName=_pn, ParameterValue=_pv)
    g.IF(g.pure(KS + ':IsValid', Object=g.get('DevMPC')), rst_mpc_init)
    didx_ = g.pure(KA + ':Array_Find', TargetArray=g.get('DevLvlKeys'), ItemToFind=g.get('DevLvl'))
    def do_dinit():
        pp_par = g.pure(KA + ':Array_Get', TargetArray=g.get('DevPPMats'), Index=didx_)['Item']
        sf_par = g.pure(KA + ':Array_Get', TargetArray=g.get('DevSFMats'), Index=didx_)['Item']
        tp_par = g.pure(KA + ':Array_Get', TargetArray=g.get('DevTopMats'), Index=didx_)['Item']
        sc_par = g.pure(KA + ':Array_Get', TargetArray=g.get('DevScatMats'), Index=didx_)['Item']
        def mk_pp():
            g.set('DevPPMid', g.call('/Script/Engine.KismetMaterialLibrary:CreateDynamicMaterialInstance', Parent=pp_par)['ReturnValue'])
            g.IF(g.pure(KS + ':IsValid', Object=sc_par), lambda: g.set('DevScatMid', g.call('/Script/Engine.KismetMaterialLibrary:CreateDynamicMaterialInstance', Parent=sc_par)['ReturnValue']))
            g.call(GS + ':GetAllActorsOfClass', ActorClass=unreal.PostProcessVolume.static_class().get_path_name()); ppv_ = N(g, g.cur.get_owning_node())
            def each_ppv(el, i):
                c_ = g.cast(el, unreal.PostProcessVolume.static_class(), 'Actor', unreal.Actor)
                g.call('/Script/Engine.PostProcessVolume:AddOrUpdateBlendable', self=g.castout(c_), InBlendableObject=pp_par, InWeight=0.0)
                g.call('/Script/Engine.PostProcessVolume:AddOrUpdateBlendable', self=g.castout(c_), InBlendableObject=g.get('DevPPMid'), InWeight=1.0)
                def sw_sc():
                    g.call('/Script/Engine.PostProcessVolume:AddOrUpdateBlendable', self=g.castout(c_), InBlendableObject=sc_par, InWeight=0.0)
                    g.call('/Script/Engine.PostProcessVolume:AddOrUpdateBlendable', self=g.castout(c_), InBlendableObject=g.get('DevScatMid'), InWeight=1.0)
                g.IF(g.pure(KS + ':IsValid', Object=g.get('DevScatMid')), sw_sc)
            g.FOREACH(ppv_['OutActors'], each_ppv)
        g.IF(g.pure(KS + ':IsValid', Object=pp_par), mk_pp)
        def mk_sf_tp():
            g.IF(g.pure(KS + ':IsValid', Object=sf_par), lambda: g.set('DevSFMid', g.call('/Script/Engine.KismetMaterialLibrary:CreateDynamicMaterialInstance', Parent=sf_par)['ReturnValue']))
            g.IF(g.pure(KS + ':IsValid', Object=tp_par), lambda: g.set('DevTopMid', g.call('/Script/Engine.KismetMaterialLibrary:CreateDynamicMaterialInstance', Parent=tp_par)['ReturnValue']))
            g.call(GS + ':GetAllActorsOfClass', ActorClass=unreal.StaticMeshActor.static_class().get_path_name()); sma_ = N(g, g.cur.get_owning_node())
            def each_sm(el, i):
                c_ = g.cast(el, unreal.StaticMeshActor.static_class(), 'Actor', unreal.Actor)
                smc_ = g.oget(g.castout(c_), 'StaticMeshComponent', '/Script/Engine.StaticMeshActor')
                m0_ = g.pure('/Script/Engine.PrimitiveComponent:GetMaterial', self=smc_, ElementIndex=0)
                def chk_m0():
                    mn_ = g.pure(KS + ':GetObjectName', Object=m0_)
                    g.IF(g.pure(KS + ':IsValid', Object=sf_par), lambda: g.IF(g.pure(KStr + ':EqualEqual_StrStr', A=mn_, B=g.pure(KS + ':GetObjectName', Object=sf_par)),
                         lambda: g.call('/Script/Engine.PrimitiveComponent:SetMaterial', self=smc_, ElementIndex=0, Material=g.get('DevSFMid'))))
                    g.IF(g.pure(KS + ':IsValid', Object=tp_par), lambda: g.IF(g.pure(KStr + ':EqualEqual_StrStr', A=mn_, B=g.pure(KS + ':GetObjectName', Object=tp_par)),
                         lambda: g.call('/Script/Engine.PrimitiveComponent:SetMaterial', self=smc_, ElementIndex=0, Material=g.get('DevTopMid'))))
                g.IF(g.pure(KS + ':IsValid', Object=m0_), chk_m0)
            g.FOREACH(sma_['OutActors'], each_sm)
        mk_sf_tp()
        g.call(GS + ':GetAllActorsOfClass', ActorClass='/Script/Engine.DirectionalLight'); dla_ = N(g, g.cur.get_owning_node())
        g.FOREACH(dla_['OutActors'], lambda el, i: g.IF(g.expr('q_i == 0', q_i=i), lambda: (g.set('DevSunAct', el), g.set('DevSun', g.oget(g.castout(g.cast(el, unreal.DirectionalLight.static_class(), 'Actor', unreal.Actor)), 'LightComponent', '/Script/Engine.Light')))))
        g.call(GS + ':GetAllActorsOfClass', ActorClass='/Script/Engine.SkyLight'); ska_ = N(g, g.cur.get_owning_node())
        g.FOREACH(ska_['OutActors'], lambda el, i: g.IF(g.expr('q_i == 0', q_i=i), lambda: g.set('DevSky', g.oget(g.castout(g.cast(el, unreal.SkyLight.static_class(), 'Actor', unreal.Actor)), 'LightComponent', '/Script/Engine.SkyLight'))))
        def read_defs():
            g.call(KA + ':Array_Clear', TargetArray=g.get('DevDef'))
            g.call(KA + ':Array_Clear', TargetArray=g.get('DevVals'))
            def push_d(val):
                g.call(KA + ':Array_Add', TargetArray=g.get('DevDef'), NewItem=val)
                g.call(KA + ':Array_Add', TargetArray=g.get('DevVals'), NewItem=val)
            def rd_sc(mid_name, pn_):
                return g.call('/Script/Engine.MaterialInstanceDynamic:K2_GetScalarParameterValue', self=g.get(mid_name), ParameterName=pn_)['ReturnValue']
            sh0_ = g.pure(KM + ':BreakColor', InColor=g.call('/Script/Engine.MaterialInstanceDynamic:K2_GetVectorParameterValue', self=g.get('DevPPMid'), ParameterName='MurkShallow')['ReturnValue'])
            dp0_ = g.pure(KM + ':BreakColor', InColor=g.call('/Script/Engine.MaterialInstanceDynamic:K2_GetVectorParameterValue', self=g.get('DevPPMid'), ParameterName='MurkDeep')['ReturnValue'])
            dr0_ = g.pure(KM + ':FClamp', Value=g.expr('(dr + dg + db) / max(0.01, sr + sg + sb)', dr=dp0_['R'], dg=dp0_['G'], db=dp0_['B'], sr=sh0_['R'], sg=sh0_['G'], sb=sh0_['B']), Min=0.05, Max=1.00)
            # Tab 0 (0..7): 1:ABOVE — TopOceanBri, TopClearK(0.35; 0=opaque..1=clear), WaveAmpCm, BoatBriK(1.0), AboveRockBriK(1.15), SunBri, SkyFill, ScreenGamma(1.0)
            g.IF(g.pure(KS + ':IsValid', Object=g.get('DevTopMid')), lambda: push_d(rd_sc('DevTopMid', 'AirSkyExposure')), lambda: push_d(1.15))
            push_d(0.35)
            push_d(rd_sc('DevPPMid', 'WaveAmpCm'))
            push_d(1.0); push_d(1.15)
            g.IF(g.pure(KS + ':IsValid', Object=g.get('DevSun')), lambda: push_d(g.oget(g.get('DevSun'), 'Intensity', '/Script/Engine.LightComponentBase')), lambda: push_d(1.5))
            g.IF(g.pure(KS + ':IsValid', Object=g.get('DevSky')), lambda: push_d(g.oget(g.get('DevSky'), 'Intensity', '/Script/Engine.LightComponentBase')), lambda: push_d(0.45))
            push_d(1.0)
            # Tab 1 (8..15): 2:BELOW — FogBri(1.0), FogR, FogG, FogB, DeepRatio, FogEndM, DepthDarkenPerM, SurfWindow
            push_d(1.0); push_d(sh0_['R']); push_d(sh0_['G']); push_d(sh0_['B']); push_d(dr0_)
            push_d(rd_sc('DevPPMid', 'FogEndM')); push_d(rd_sc('DevPPMid', 'DepthDarkenPerM'))
            g.IF(g.pure(KS + ':IsValid', Object=g.get('DevSFMid')), lambda: push_d(rd_sc('DevSFMid', 'SurfWindow')), lambda: push_d(1.25))
            # Tab 2 (16..23): 3:UW WORLD — WorldBriK(1.0), GroundTintR(1.0), GroundTintG(1.0), GroundTintB(1.0), VegBriK(1.0), SharkBriK(1.0), CausGlobal, PlantSwayK(1.0)
            push_d(1.0); push_d(1.0); push_d(1.0); push_d(1.0); push_d(1.0); push_d(1.0)
            push_d(rd_sc('DevPPMid', 'CausGlobal'))
            push_d(1.0)
            # Tab 3 (24..31): 4:UW FX — SurfTIR, SurfFogK(0.0), RefractK, SnowK(1.0), SnowBriK(1.0), SnowSizeK(1.0), TorchPower(120.0), TorchBeam/Snow(1.0)
            g.IF(g.pure(KS + ':IsValid', Object=g.get('DevSFMid')), lambda: push_d(rd_sc('DevSFMid', 'SurfTIR')), lambda: push_d(0.60))
            push_d(0.0)
            push_d(rd_sc('DevPPMid', 'RefractK'))
            push_d(1.0); push_d(1.0); push_d(1.0); push_d(120.0); push_d(1.0)
            # Tab 4 (32..43): 5:ABYSS — AbyssStartM(14.0), AbyssGradStr(0.75), SurfTintR/G/B(1.0), BoatUnderBri(1.35), OutSkyBri(1.0), SurfBri(1.0), UnderSurfTintR/G/B(1.0), FishBriK(1.0)
            push_d(14.0); push_d(0.75); push_d(1.0); push_d(1.0); push_d(1.0); push_d(1.35); push_d(1.0); push_d(1.0); push_d(1.0); push_d(1.0); push_d(1.0); push_d(1.0)
            g.set('DevReady', True)
            g.set('DevRstConf31', False)
            # R31: Apply author canonical baked per-level preset (14 levels, with TopClearK already flipped to intuitive polarity!) as DevDef & DevVals!
            def apply_baked31():
                def copy_bk(bi):
                    bv_ = g.pure(KA + ':Array_Get', TargetArray=g.get('DevBakeVals31'), Index=g.expr('q_d * 44 + q_b', q_d=didx_, q_b=bi))['Item']
                    g.call(KA + ':Array_Set', TargetArray=g.get('DevDef'), Index=bi, Item=bv_, bSizeToFit=False)
                    g.call(KA + ':Array_Set', TargetArray=g.get('DevVals'), Index=bi, Item=bv_, bSizeToFit=False)
                g.FOR(0, 43, copy_bk)
                g.set('DevBaked31', True)
                g.call(CP('BP_SharkGameMode') + ':DevApply')
                g.call(KS + ':PrintString', InString=cat(g, '[devtune31] applied baked preset for ', g.get('DevLvl')), bPrintToScreen=False, bPrintToLog=True)
            has_bk31_ = g.pure(KM + ':BooleanAND', A=g.expr('q_i < q_n', q_i=didx_, q_n=g.pure(KA + ':Array_Length', TargetArray=g.get('DevBakeHas31'))),
                               B=g.expr('q_m >= ((q_i + 1) * 44)', q_m=g.pure(KA + ':Array_Length', TargetArray=g.get('DevBakeVals31')), q_i=didx_))
            g.IF(has_bk31_, lambda: g.IF(g.pure(KA + ':Array_Get', TargetArray=g.get('DevBakeHas31'), Index=didx_)['Item'], apply_baked31))
            # R31: Load user override slot DevTuneV6_<DevLvl> if saved on disk (otherwise author baked 16/16 preset applies cleanly!)
            slot_ = cat(g, 'DevTuneV6_', g.get('DevLvl'))
            def ld_sav():
                c_ = g.cast(g.call(GS + ':LoadGameFromSlot', SlotName=slot_, UserIndex=0)['ReturnValue'], DTc, 'SaveGame', unreal.SaveGame)
                g.set('DevSav', g.castout(c_))
                def cp_sav():
                    svv_ = g.oget(g.get('DevSav'), 'Vals', DTP)
                    sv_len_ = g.pure(KA + ':Array_Length', TargetArray=svv_)
                    def do_cp():
                        lim_ = g.pure(KM + ':Min', A=44, B=sv_len_)
                        g.FOREACH(svv_, lambda el, i: g.IF(g.expr('q_i < q_lm', q_i=i, q_lm=lim_), lambda: g.call(KA + ':Array_Set', TargetArray=g.get('DevVals'), Index=i, Item=el, bSizeToFit=False)))
                        g.call(CP('BP_SharkGameMode') + ':DevApply')
                        g.set('DevToast', cat(g, 'LOADED CUSTOM PRESET: ', g.get('DevLvl')))
                        g.set('DevToastUntil', g.expr('q_rt + 4.5', q_rt=g.pure(GS + ':GetRealTimeSeconds')))
                        g.call(KS + ':PrintString', InString=cat(g, '[devtune] loaded preset ', slot_), bPrintToScreen=False, bPrintToLog=True)
                    g.IF(g.expr('q_n >= 32', q_n=sv_len_), do_cp)
                g.IF(g.pure(KS + ':IsValid', Object=g.get('DevSav')), cp_sav)
            g.IF(g.call(GS + ':DoesSaveGameExist', SlotName=slot_, UserIndex=0)['ReturnValue'], ld_sav,
                 lambda: g.IF(g.expr('(abs(UserBright - 1.0) > 0.01) || (abs(UserWaterBri - 1.0) > 0.01)'), lambda: g.call(CP('BP_SharkGameMode') + ':ApplyUserBri', Bri=g.get('UserBright'), WBri=g.get('UserWaterBri'))))
        g.IF(g.pure(KS + ':IsValid', Object=g.get('DevPPMid')), read_defs)
    g.IF(g.expr('q_i >= 0', q_i=didx_), do_dinit)

    # R22+R34: Live Settings Display Brightness + Underwater Visibility/Brightness (scales RELATIVE to baked DevDef so 1.0/1.0 is 100% identity with author 16/16 map presets!)
    g = gm_ubri
    g.set('UserBright', g.pure(KM + ':FClamp', Value=g.entry('Bri'), Min=0.50, Max=2.00))
    g.set('UserWaterBri', g.pure(KM + ':FClamp', Value=g.entry('WBri'), Min=0.50, Max=2.00))
    pc_ub = g.pure(GS + ':GetPlayerController', PlayerIndex=0)
    def ubri_rel34():
        df_ = lambda i: g.pure(KA + ':Array_Get', TargetArray=g.get('DevDef'), Index=i)['Item']
        wb_ = g.get('UserWaterBri')
        eff_gam = g.expr('a * b', a=df_(7), b=g.get('UserBright'))
        g.call(KS + ':ExecuteConsoleCommand', Command=cat(g, 'gamma ', g.pure(KStr + ':Conv_DoubleToString', InDouble=g.expr('q_g * 2.2', q_g=eff_gam))), SpecificPlayer=pc_ub)
        w_eff = g.expr('a * b', a=df_(16), b=wb_)
        v_eff = g.expr('a * b', a=df_(20), b=wb_)
        sh_eff = g.expr('a * (0.5 + 0.5 * b)', a=df_(21), b=wb_)
        fi_eff = g.expr('a * (0.5 + 0.5 * b)', a=df_(43), b=wb_)
        def set_mpc_r():
            mp_u = g.get('DevMPC')
            g.call('/Script/Engine.KismetMaterialLibrary:SetScalarParameterValue', Collection=mp_u, ParameterName='WorldBriK', ParameterValue=w_eff)
            g.call('/Script/Engine.KismetMaterialLibrary:SetScalarParameterValue', Collection=mp_u, ParameterName='VegBriK', ParameterValue=v_eff)
            g.call('/Script/Engine.KismetMaterialLibrary:SetScalarParameterValue', Collection=mp_u, ParameterName='SharkBriK', ParameterValue=sh_eff)
            g.call('/Script/Engine.KismetMaterialLibrary:SetScalarParameterValue', Collection=mp_u, ParameterName='FishBriK', ParameterValue=fi_eff)
        g.IF(g.pure(KS + ':IsValid', Object=g.get('DevMPC')), set_mpc_r)
        fk_rel = g.pure(KM + ':FClamp', Value=g.expr('0.45 + 0.55 * q_w', q_w=wb_), Min=0.45, Max=1.85)
        fk_ = g.expr('a * b', a=df_(8), b=fk_rel)
        dr_u = df_(12)
        sh_u = g.pure(KM + ':MakeColor', R=g.expr('a * b', a=df_(9), b=fk_), G=g.expr('a * b', a=df_(10), b=fk_), B=g.expr('a * b', a=df_(11), b=fk_), A=1.0)
        dp_u = g.pure(KM + ':MakeColor', R=g.expr('a * b * c', a=df_(9), b=fk_, c=dr_u), G=g.expr('a * b * c', a=df_(10), b=fk_, c=dr_u), B=g.expr('a * b * c', a=df_(11), b=fk_, c=dr_u), A=1.0)
        dd_u = g.expr('d / max(0.5, q_w * q_w * 0.7 + 0.3)', d=df_(14), q_w=wb_)
        fe_u = g.expr('f * max(0.65, min(1.45, 0.65 + 0.35 * q_w))', f=df_(13), q_w=wb_)
        def set_pp_u():
            g.call('/Script/Engine.MaterialInstanceDynamic:SetVectorParameterValue', self=g.get('DevPPMid'), ParameterName='MurkShallow', Value=sh_u)
            g.call('/Script/Engine.MaterialInstanceDynamic:SetVectorParameterValue', self=g.get('DevPPMid'), ParameterName='MurkDeep', Value=dp_u)
            g.call('/Script/Engine.MaterialInstanceDynamic:SetScalarParameterValue', self=g.get('DevPPMid'), ParameterName='DepthDarkenPerM', Value=dd_u)
            g.call('/Script/Engine.MaterialInstanceDynamic:SetScalarParameterValue', self=g.get('DevPPMid'), ParameterName='CamDarkPerM', Value=g.expr('d * 0.45', d=dd_u))
            g.call('/Script/Engine.MaterialInstanceDynamic:SetScalarParameterValue', self=g.get('DevPPMid'), ParameterName='FogEndM', Value=fe_u)
        g.IF(g.pure(KS + ':IsValid', Object=g.get('DevPPMid')), set_pp_u)
        g.IF(g.pure(KS + ':IsValid', Object=g.get('DevScatMid')), lambda: g.call('/Script/Engine.MaterialInstanceDynamic:SetScalarParameterValue', self=g.get('DevScatMid'), ParameterName='FogEndM', Value=fe_u))
        g.call(KA + ':Array_Set', TargetArray=g.get('DevVals'), Index=7,  Item=eff_gam, bSizeToFit=False)
        g.call(KA + ':Array_Set', TargetArray=g.get('DevVals'), Index=8,  Item=fk_, bSizeToFit=False)
        g.call(KA + ':Array_Set', TargetArray=g.get('DevVals'), Index=13, Item=fe_u, bSizeToFit=False)
        g.call(KA + ':Array_Set', TargetArray=g.get('DevVals'), Index=14, Item=dd_u, bSizeToFit=False)
        g.call(KA + ':Array_Set', TargetArray=g.get('DevVals'), Index=16, Item=w_eff, bSizeToFit=False)
        g.call(KA + ':Array_Set', TargetArray=g.get('DevVals'), Index=20, Item=v_eff, bSizeToFit=False)
        g.call(KA + ':Array_Set', TargetArray=g.get('DevVals'), Index=21, Item=sh_eff, bSizeToFit=False)
        g.call(KA + ':Array_Set', TargetArray=g.get('DevVals'), Index=43, Item=fi_eff, bSizeToFit=False)
    def ubri_fb34():
        g.call(KS + ':ExecuteConsoleCommand', Command=cat(g, 'gamma ', g.pure(KStr + ':Conv_DoubleToString', InDouble=g.expr('UserBright * 2.2'))), SpecificPlayer=pc_ub)
        def ubri_mpc():
            mp_u = g.get('DevMPC')
            g.call('/Script/Engine.KismetMaterialLibrary:SetScalarParameterValue', Collection=mp_u, ParameterName='WorldBriK', ParameterValue=g.get('UserWaterBri'))
            g.call('/Script/Engine.KismetMaterialLibrary:SetScalarParameterValue', Collection=mp_u, ParameterName='VegBriK', ParameterValue=g.get('UserWaterBri'))
            g.call('/Script/Engine.KismetMaterialLibrary:SetScalarParameterValue', Collection=mp_u, ParameterName='SharkBriK', ParameterValue=g.expr('0.5 + 0.5 * UserWaterBri'))
            g.call('/Script/Engine.KismetMaterialLibrary:SetScalarParameterValue', Collection=mp_u, ParameterName='FishBriK', ParameterValue=g.expr('0.5 + 0.5 * UserWaterBri'))
        g.IF(g.pure(KS + ':IsValid', Object=g.get('DevMPC')), ubri_mpc)
    g.IF(g.expr('DevReady && (q_nd >= 44) && (q_nv >= 44)', q_nd=g.pure(KA + ':Array_Length', TargetArray=g.get('DevDef')), q_nv=g.pure(KA + ':Array_Length', TargetArray=g.get('DevVals'))), ubri_rel34, ubri_fb34)

    g = gm_dsav
    def do_dsav():
        g.set('DevRstConf31', False)
        slot_ = cat(g, 'DevTuneV6_', g.get('DevLvl'))
        c_ = g.cast(g.call(GS + ':CreateSaveGameObject', SaveGameClass=DTP)['ReturnValue'], DTc, 'SaveGame', unreal.SaveGame)
        g.set('DevSav', g.castout(c_))
        g.oset(g.get('DevSav'), 'LevelName', g.get('DevLvl'), DTP)
        g.oset(g.get('DevSav'), 'Vals', g.get('DevVals'), DTP)
        g.call(GS + ':SaveGameToSlot', SaveGameObject=g.get('DevSav'), SlotName=slot_, UserIndex=0)
        g.set('DevToast', cat(g, 'SAVED CUSTOM PRESET: ', g.get('DevLvl')))
        g.set('DevToastUntil', g.expr('q_rt + 5.0', q_rt=g.pure(GS + ':GetRealTimeSeconds')))
        dv_ = lambda i: g.pure(KStr + ':Conv_DoubleToString', InDouble=g.pure(KA + ':Array_Get', TargetArray=g.get('DevVals'), Index=i)['Item'])
        log_parts = ['[DEVTUNE_SAVE] ', g.get('DevLvl'), ' = ']
        for idx_ in range(44):
            if idx_ > 0: log_parts.append(',')
            log_parts.append(dv_(idx_))
        g.call(KS + ':PrintString', InString=cat(g, *log_parts), bPrintToScreen=False, bPrintToLog=True)
    g.IF(g.expr('DevReady && (q_n >= 44)', q_n=g.pure(KA + ':Array_Length', TargetArray=g.get('DevVals'))), do_dsav)

    g = gm_drst
    def do_drst():
        # R31 (Bug 00304): 2-step confirmation guard so accidental single Reset press NEVER wipes a saved preset!
        rt_rst_ = g.pure(GS + ':GetRealTimeSeconds')
        def exec_drst():
            g.set('DevRstConf31', False)
            slot_ = cat(g, 'DevTuneV6_', g.get('DevLvl'))
            g.call(GS + ':DeleteGameInSlot', SlotName=slot_, UserIndex=0)
            g.call(KA + ':Array_Clear', TargetArray=g.get('DevVals'))
            g.FOREACH(g.get('DevDef'), lambda el, i: g.call(KA + ':Array_Add', TargetArray=g.get('DevVals'), NewItem=el))
            g.call(CP('BP_SharkGameMode') + ':DevApply')
            g.set('DevToast', 'RESET TO DEFAULT MAP PRESET')
            g.set('DevToastUntil', g.expr('q_rt + 4.0', q_rt=rt_rst_))
            g.call(KS + ':PrintString', InString=cat(g, '[devtune] reset confirmed ', slot_), bPrintToScreen=False, bPrintToLog=True)
        def arm_drst():
            g.set('DevRstConf31', True); g.set('DevRstT031', rt_rst_)
            g.set('DevToast', 'PRESS RESET AGAIN WITHIN 4S TO CONFIRM!')
            g.set('DevToastUntil', g.expr('q_rt + 4.0', q_rt=rt_rst_))
        g.IF(g.expr('DevRstConf31 && ((q_rt - DevRstT031) <= 4.0)', q_rt=rt_rst_), exec_drst, arm_drst)
    g.IF(g.expr('DevReady && (q_n >= 44)', q_n=g.pure(KA + ':Array_Length', TargetArray=g.get('DevDef'))), do_drst)

    # DevAction(Act: 0=GodMode, 1=NoClip, 2=SwimSpeed, 3=FreezeSharks, 4=ToggleLight, 5=HideVeg, 6=HideBorders, 7=WarpSurface, 8=WarpSeabed, 9=ClearSharks)
    g = gm_dact
    act_ = g.entry('Act')
    pw_a = g.pure(GS + ':GetPlayerPawn', PlayerIndex=0)
    rt_a = lambda: g.pure(GS + ':GetRealTimeSeconds')
    def toast_a(txt):
        g.set('DevToast', txt); g.set('DevToastUntil', g.expr('q_rt + 3.5', q_rt=rt_a()))
    # 0: God Mode
    g.IF(g.expr('q_a == 0', q_a=act_), lambda: (g.set('DevGod', g.expr('!DevGod')), toast_a(g.pure(KM + ':SelectString', A='GOD MODE: ON (INF HP/O2/AMMO)', B='GOD MODE: OFF', bPickA=g.get('DevGod')))))
    # 1: NoClip / Ghost
    def act_noclip():
        g.set('DevNoClip', g.expr('!DevNoClip'))
        g.IF(g.pure(KS + ':IsValid', Object=pw_a), lambda: g.call('/Script/Engine.Actor:SetActorEnableCollision', self=pw_a, bNewActorEnableCollision=g.expr('!DevNoClip')))
        toast_a(g.pure(KM + ':SelectString', A='NOCLIP GHOST: ON (FLY THRU WALLS)', B='NOCLIP GHOST: OFF', bPickA=g.get('DevNoClip')))
    g.IF(g.expr('q_a == 1', q_a=act_), act_noclip)
    # 2: Swim Speed (1x / 2.5x / 5x)
    def act_spd():
        g.set('DevSpdMode', g.pure(KM + ':Percent_IntInt', A=g.expr('DevSpdMode + 1'), B=3))
        mul_ = g.pure(KM + ':SelectFloat', A=1.0, B=g.pure(KM + ':SelectFloat', A=2.5, B=5.0, bPickA=g.expr('DevSpdMode == 1')), bPickA=g.expr('DevSpdMode == 0'))
        def set_spd():
            dc_ = g.cast(pw_a, Dc, 'Actor', unreal.Actor)
            cm_ = g.oget(g.castout(dc_), 'CharacterMovement', '/Script/Engine.Character')
            g.set('MaxFlySpeed', g.expr('150.0 * q_m', q_m=mul_), '/Script/Engine.CharacterMovementComponent', target=cm_)
        g.IF(g.pure(KS + ':IsValid', Object=pw_a), set_spd)
        toast_a(g.pure(KM + ':SelectString', A='SWIM SPEED: 1X NORMAL', B=g.pure(KM + ':SelectString', A='SWIM SPEED: 2.5X FAST', B='SWIM SPEED: 5X TURBO', bPickA=g.expr('DevSpdMode == 1')), bPickA=g.expr('DevSpdMode == 0')))
    g.IF(g.expr('q_a == 2', q_a=act_), act_spd)
    # 3: Freeze Sharks (SetActorTickEnabled cleanly freezes/unfreezes sharks in place for close-up inspection!)
    def act_frz():
        g.set('DevFreeze', g.expr('!DevFreeze'))
        g.call(GS + ':GetAllActorsOfClass', ActorClass=Sc.get_path_name()); sha_ = N(g, g.cur.get_owning_node())
        g.FOREACH(sha_['OutActors'], lambda el, i: g.call('/Script/Engine.Actor:SetActorTickEnabled', self=el, bEnabled=g.expr('!DevFreeze')))
        toast_a(g.pure(KM + ':SelectString', A='SHARKS FROZEN (INSPECT UP CLOSE)', B='SHARKS UNFROZEN', bPickA=g.get('DevFreeze')))
    g.IF(g.expr('q_a == 3', q_a=act_), act_frz)
    # 4: Toggle Flashlight
    def act_lit():
        def do_l():
            dc_ = g.cast(pw_a, Dc, 'Actor', unreal.Actor)
            g.call(CP('BP_Diver') + ':ToggleLight', self=g.castout(dc_))
        g.IF(g.pure(KS + ':IsValid', Object=pw_a), do_l)
        toast_a('FLASHLIGHT TOGGLED')
    g.IF(g.expr('q_a == 4', q_a=act_), act_lit)
    # 5: Hide / Show Coral & Veg
    def act_veg():
        g.set('DevHideVeg', g.expr('!DevHideVeg'))
        for tg_ in ('Cand75Veg', 'Veg1', 'Veg2'):
            g.call(GS + ':GetAllActorsWithTag', Tag=tg_); va_ = N(g, g.cur.get_owning_node())
            g.FOREACH(va_['OutActors'], lambda el, i: g.call('/Script/Engine.Actor:SetActorHiddenInGame', self=el, bNewHidden=g.get('DevHideVeg')))
        toast_a(g.pure(KM + ':SelectString', A='CORAL & PLANTS: HIDDEN', B='CORAL & PLANTS: VISIBLE', bPickA=g.get('DevHideVeg')))
    g.IF(g.expr('q_a == 5', q_a=act_), act_veg)
    # 6: Hide / Show Map Borders
    def act_bdr():
        g.set('DevHideBdr', g.expr('!DevHideBdr'))
        g.call(GS + ':GetAllActorsWithTag', Tag='Cand75EdgeMirror'); ba_ = N(g, g.cur.get_owning_node())
        g.FOREACH(ba_['OutActors'], lambda el, i: g.call('/Script/Engine.Actor:SetActorHiddenInGame', self=el, bNewHidden=g.get('DevHideBdr')))
        toast_a(g.pure(KM + ':SelectString', A='MAP BORDERS: HIDDEN', B='MAP BORDERS: VISIBLE', bPickA=g.get('DevHideBdr')))
    g.IF(g.expr('q_a == 6', q_a=act_), act_bdr)
    # 7: Warp to Surface
    def act_wsurf():
        def do_ws():
            pl_ = g.brk(g.pure('/Script/Engine.Actor:K2_GetActorLocation', self=pw_a))
            g.call('/Script/Engine.Actor:K2_SetActorLocation', self=pw_a, NewLocation=g.vec(pl_['X'], pl_['Y'], g.expr('WaterSurfaceZ - 35.0')), bSweep=False, bTeleport=True)
        g.IF(g.pure(KS + ':IsValid', Object=pw_a), do_ws)
        toast_a('WARPED TO WATER SURFACE')
    g.IF(g.expr('q_a == 7', q_a=act_), act_wsurf)
    # 8: Warp to Seabed
    def act_wbed():
        def do_wb():
            pl_ = g.brk(g.pure('/Script/Engine.Actor:K2_GetActorLocation', self=pw_a))
            tr_ = g.call(KS + ':LineTraceSingle', Start=g.vec(pl_['X'], pl_['Y'], g.expr('WaterSurfaceZ - 50.0')), End=g.vec(pl_['X'], pl_['Y'], g.expr('WaterSurfaceZ - 15000.0')), TraceChannel='TraceTypeQuery1', bTraceComplex=True, DrawDebugType='None', bIgnoreSelf=True)
            hz_ = g.brk(g.pure(GS + ':BreakHitResult', Hit=tr_['OutHit'])['Location'])['Z']
            g.IF(tr_['ReturnValue'], lambda: g.call('/Script/Engine.Actor:K2_SetActorLocation', self=pw_a, NewLocation=g.vec(pl_['X'], pl_['Y'], g.expr('q_z + 200.0', q_z=hz_)), bSweep=False, bTeleport=True))
        g.IF(g.pure(KS + ':IsValid', Object=pw_a), do_wb)
        toast_a('WARPED TO SEABED (+2M)')
    g.IF(g.expr('q_a == 8', q_a=act_), act_wbed)
    # 9: Clear All Sharks
    def act_clr():
        g.call(GS + ':GetAllActorsOfClass', ActorClass=Sc.get_path_name()); sha_ = N(g, g.cur.get_owning_node())
        g.FOREACH(sha_['OutActors'], lambda el, i: g.call('/Script/Engine.Actor:K2_DestroyActor', self=el))
        toast_a('ALL SHARKS CLEARED')
    g.IF(g.expr('q_a == 9', q_a=act_), act_clr)
    # 10: Cycle Photo Shark Species (0..len(SP30_UI)-1)
    def sp_lbl_cur():
        cur_ = SP30_UI[0][1]
        for idx_s, (_sk, sl_) in enumerate(SP30_UI[1:], 1):
            cur_ = g.pure(KM + ':SelectString', A=sl_, B=cur_, bPickA=g.expr('DevSpawnSp == %d' % idx_s))
        return cur_
    def act_cycsp():
        g.set('DevSpawnSp', g.pure(KM + ':Percent_IntInt', A=g.expr('DevSpawnSp + 1'), B=len(SP30_UI)))
        toast_a(cat(g, 'SPAWN SPECIES: ', sp_lbl_cur()))
    g.IF(g.expr('q_a == 10', q_a=act_), act_cycsp)
    # 11: Spawn Selected Shark In Front Of Camera (3/4 photo portrait angle, respects Freeze & Show Teeth!)
    def act_spawnshk():
        cm_s = g.pure(GS + ':GetPlayerCameraManager', PlayerIndex=0)
        cl_s = g.pure('/Script/Engine.PlayerCameraManager:GetCameraLocation', self=cm_s)
        cr_s = g.pure('/Script/Engine.PlayerCameraManager:GetCameraRotation', self=cm_s)
        cr_b = g.pure(KM + ':BreakRotator', InRot=cr_s)
        fwd_s = g.pure(KM + ':GetForwardVector', InRot=cr_s)
        sl_raw = g.brk(g.vadd(cl_s, g.vmul(fwd_s, 540.0)))
        sl_z = g.pure(KM + ':FMin', A=sl_raw['Z'], B=g.expr('WaterSurfaceZ - 150.0'))
        sl_pos = g.vec(sl_raw['X'], sl_raw['Y'], sl_z)
        sl_rot = g.pure(KM + ':MakeRotator', Roll=0.0, Pitch=0.0, Yaw=g.expr('y + 145.0', y=cr_b['Yaw']))
        tr_s = g.pure(KM + ':MakeTransform', Location=sl_pos, Rotation=sl_rot, Scale=g.vec(1.0, 1.0, 1.0))
        sp_b = g.call(GS + ':BeginDeferredActorSpawnFromClass', ActorClass=Sc.get_path_name(), SpawnTransform=tr_s, CollisionHandlingOverride='AlwaysSpawn')
        sc_a = g.cast(sp_b['ReturnValue'], Sc, 'Actor', unreal.Actor)
        def set_sp_da():
            fi_ = g.pure(KA + ':Array_Get', TargetArray=g.get('SpFirst'), Index=g.get('DevSpawnSp'))['Item']
            da_ = g.pure(KA + ':Array_Get', TargetArray=g.get('SpPool'), Index=fi_)['Item']
            g.IF(g.pure(KS + ':IsValid', Object=da_), lambda: g.oset(g.castout(sc_a), 'Species', da_, CP('BP_Shark')))
        g.IF(g.expr('(DevSpawnSp >= 0) && (DevSpawnSp < nf) && (np > 0)', nf=g.pure(KA + ':Array_Length', TargetArray=g.get('SpFirst')), np=g.pure(KA + ':Array_Length', TargetArray=g.get('SpPool'))), set_sp_da)
        g.call(GS + ':FinishSpawningActor', Actor=sp_b['ReturnValue'], SpawnTransform=tr_s)
        g.call(CP('BP_Shark') + ':InitSpecies', self=g.castout(sc_a))
        g.call('/Script/Engine.Actor:SetActorTickEnabled', self=sp_b['ReturnValue'], bEnabled=g.expr('!DevFreeze'))
        def open_spawn_jaw():
            sm_ = g.oget(g.castout(sc_a), 'Mesh', CP('BP_Shark'))
            g.oset(g.castout(sc_a), 'JawS', 1.0, CP('BP_Shark'))
            g.call('/Script/Engine.SkeletalMeshComponent:SetMorphTarget', self=sm_, MorphTargetName='JawOpen', Value=1.0, bRemoveZeroWeight=False)
            g.call('/Script/Engine.SkeletalMeshComponent:SetMorphTarget', self=sm_, MorphTargetName='BiteLift', Value=1.0, bRemoveZeroWeight=False)
            g.call('/Script/Engine.MeshComponent:SetScalarParameterValueOnMaterials', self=sm_, ParameterName='JawOpen', ParameterValue=1.0)
            g.call('/Script/Engine.MeshComponent:SetScalarParameterValueOnMaterials', self=sm_, ParameterName='JawD', ParameterValue=0.0)
        g.IF(g.get('DevTeeth'), open_spawn_jaw)
        toast_a(cat(g, 'SPAWNED ', sp_lbl_cur(), ' IN FRONT OF CAMERA!'))
    g.IF(g.expr('q_a == 11', q_a=act_), act_spawnshk)
    # 12: Toggle Show Teeth (Photo Pose — opens jaws wide + BiteLift on all live/frozen sharks!)
    def act_teeth():
        g.set('DevTeeth', g.expr('!DevTeeth'))
        g.call(GS + ':GetAllActorsOfClass', ActorClass=Sc.get_path_name()); sha_t = N(g, g.cur.get_owning_node())
        def apply_t(el, i):
            sc_t = g.cast(el, Sc, 'Actor', unreal.Actor)
            sm_t = g.oget(g.castout(sc_t), 'Mesh', CP('BP_Shark'))
            jv_t = g.pure(KM + ':SelectFloat', A=1.0, B=0.0, bPickA=g.get('DevTeeth'))
            g.oset(g.castout(sc_t), 'JawS', jv_t, CP('BP_Shark'))
            g.call('/Script/Engine.SkeletalMeshComponent:SetMorphTarget', self=sm_t, MorphTargetName='JawOpen', Value=jv_t, bRemoveZeroWeight=False)
            g.call('/Script/Engine.SkeletalMeshComponent:SetMorphTarget', self=sm_t, MorphTargetName='BiteLift', Value=jv_t, bRemoveZeroWeight=False)
            g.call('/Script/Engine.MeshComponent:SetScalarParameterValueOnMaterials', self=sm_t, ParameterName='JawOpen', ParameterValue=jv_t)
            g.call('/Script/Engine.MeshComponent:SetScalarParameterValueOnMaterials', self=sm_t, ParameterName='JawD', ParameterValue=0.0)
        g.FOREACH(sha_t['OutActors'], apply_t)
        toast_a(g.pure(KM + ':SelectString', A='SHOW TEETH (PHOTO POSE): ON', B='SHOW TEETH (PHOTO POSE): OFF', bPickA=g.get('DevTeeth')))
    g.IF(g.expr('q_a == 12', q_a=act_), act_teeth)
    # 13: Toggle Hide In-Game HUD (for clean F3 shark & landscape photos!)
    g.IF(g.expr('q_a == 13', q_a=act_), lambda: (g.set('DevHideHUD', g.expr('!DevHideHUD')), toast_a(g.pure(KM + ':SelectString', A='IN-GAME HUD: HIDDEN (PRESS F3 FOR PHOTO)', B='IN-GAME HUD: SHOWN', bPickA=g.get('DevHideHUD')))))

    BEL.compile_blueprint(GMbp)
    log('GM errors', errors(GMbp))
except Exception:
    log('GM FAIL', traceback.format_exc())
def cat(g, *parts):
    cur = parts[0]
    for p_ in parts[1:]:
        cur = g.pure(KStr + ':Concat_StrStr', A=cur, B=p_)
    return cur
# ============ 3. Diver
DCP = CP('BP_Diver'); GCP = CP('BP_SharkGameMode'); SCP = CP('BP_Shark'); PCP = CP('BP_Spear')
CMC = '/Script/Engine.CharacterMovementComponent'
def key(g, k):
    pc = g.pure(GS + ':GetPlayerController', PlayerIndex=0)
    return g.pure('/Script/Engine.PlayerController:IsInputKeyDown', self=pc, Key=k)
def b2f(g, b): return g.pure(KM + ':Conv_BoolToDouble', InBool=b)
RES60 = ['1280x720', '1600x900', '1920x1080', '2560x1440', '3840x2160', '2560x1080', '3440x1440', '3840x1600', '5120x1440']   # UW60 GfxRes 0..8
def nat61(g):   # NATIVE61: desktop resolution as 'WxH' (GetGameUserSettings is not pure -> exec call, like PRUNE60)
    gus_ = g.call('/Script/Engine.GameUserSettings:GetGameUserSettings')['ReturnValue']
    v_ = g.pure(KM + ':BreakVector2D', InVec=g.pure(KM + ':Conv_IntPointToVector2D', InIntPoint=g.pure('/Script/Engine.GameUserSettings:GetDesktopResolution', self=gus_)))
    return cat(g, i2s(g, g.pure(KM + ':FTrunc', A=v_['X'])), 'x', i2s(g, g.pure(KM + ':FTrunc', A=v_['Y'])))
def res60(g):
    r_ = RES60[0]
    for i_, t_ in enumerate(RES60[1:], 1): r_ = g.pure(KM + ':SelectString', A=t_, B=r_, bPickA=g.expr('GfxRes == %d' % i_))
    return g.pure(KM + ':SelectString', A=nat61(g), B=r_, bPickA=g.expr('GfxRes == 9'))   # NATIVE61
def hp60(g):   # UW60 Hor+: keep the 16:9 vertical view, widen horizontally for wider windows; narrower than 16:9 = unchanged horizontal FOV
    a_ = g.expr('max(1.0, (VW / max(1.0, VH)) / 1.7777778)')
    return g.expr('min(150.0, 2.0 * t)', t=g.pure(KM + ':DegAtan', A=g.expr('a * b', a=a_, b=g.pure(KM + ':DegTan', A=g.expr('GfxFOV * 0.5')))))
MSP28 = '/Script/Engine.MeshComponent:SetScalarParameterValueOnMaterials'
def bend28(g, b2f):   # R22: all 9 shark rigs use rebuilt 16-bone ABP_Spine54 — lock BENDARC material WPO strictly to 0.0!
    g.call(MSP28, self=g.get('Mesh'), ParameterName='BendD', ParameterValue=0.0)
    g.call(MSP28, self=g.get('Mesh'), ParameterName='Bend', ParameterValue=0.0)
    g.set('BendL', 0.0)
def jaw28(g, jaw_):   # S28g MV fix: same for the JAWHINGE jaw (prev = JawOpen + JawD)
    g.call(MSP28, self=g.get('Mesh'), ParameterName='JawD', ParameterValue=g.expr('JawL - j', j=jaw_))
    g.call(MSP28, self=g.get('Mesh'), ParameterName='JawOpen', ParameterValue=jaw_)
    g.set('JawL', jaw_)
def mvz28(g):   # S28g: states that do not drive bend/jaw (menu, non-hunt match states, dead jaw): no stale previous-frame delta
    g.call(MSP28, self=g.get('Mesh'), ParameterName='BendD', ParameterValue=0.0)
    g.call(MSP28, self=g.get('Mesh'), ParameterName='JawD', ParameterValue=0.0)
try:
    # ShowMsg
    g = d_msg; g.set('MsgText', g.entry('Text')); g.set('MsgUntil', g.expr('Now + t', t=g.entry('Secs')))
    # S25 F: ToggleLight - dive flashlight on/off (DiveLight + DiveBeam + DiveHandFill); same in random and career, above and below water
    g = d_light
    g.set('LightOn', g.expr('!LightOn'))
    g.call('/Script/Engine.SceneComponent:SetVisibility', self=g.get('DiveLight'), bNewVisibility=g.get('LightOn'), bPropagateToChildren=False)
    g.call('/Script/Engine.SceneComponent:SetVisibility', self=g.get('DiveBeam'), bNewVisibility=g.get('LightOn'), bPropagateToChildren=False)
    g.call('/Script/Engine.SceneComponent:SetVisibility', self=g.get('DiveHandFill'), bNewVisibility=g.get('LightOn'), bPropagateToChildren=False)
    g.play(SND('int_click'), 0.35)
    g.call(KS + ':PrintString', InString=g.pure(KStr + ':Concat_StrStr', A='[light] on=', B=g.pure(KStr + ':Conv_BoolToString', InBool=g.get('LightOn'))), bPrintToScreen=False, bPrintToLog=True)
    # Equip
    g = d_equip
    gm = g.get('GM')
    def eq():
        arr = g.oget(gm, 'Weapons', GCP)
        n_w27 = g.pure(KA + ':Array_Length', TargetArray=arr)
        wi_27 = g.pure(KM + ':Clamp', Value=g.oget(gm, 'WeaponIndex', GCP), Min=0, Max=g.pure(KM + ':Max', A=0, B=g.expr('n - 1', n=n_w27)))
        g.oset(gm, 'WeaponIndex', wi_27, GCP)
        g.set('SavedWIdx27', wi_27); g.set('KnifeOn27', False)
        it = g.pure(KA + ':Array_Get', TargetArray=arr, Index=wi_27)
        g.set('W', it['Item'])
        g.set('Ammo', g.oget(g.get('W'), 'Ammo', WDP)); g.set('SavedAmmo27', g.get('Ammo')); g.set('WState', 0); g.set('WTimer', 0.0); g.set('SavedWState34', 0); g.set('SavedWTimer34', 0.0)
        def ammo35_eq():   # AMMO35: AustraliaReef career (CareerIdx 5) speargun start ammo = 2
            g.set('Ammo', g.pure(KM + ':Min', A=g.get('Ammo'), B=2))
            g.call(KS + ':PrintString', InString='[ammo35] AustraliaReef career ammo capped to 2 on Equip', bPrintToScreen=False, bPrintToLog=True)
        g.IF(g.expr('c == 5', c=g.oget(gm, 'CareerIdx', GCP)), ammo35_eq)
        g.set('O2Max', g.expr('t * (1.0 + m)', t=g.oget(gm, 'TankSeconds', GCP), m=g.oget(gm, 'O2ModSum', GCP)))
        g.set('O2', g.get('O2Max')); g.set('Health', 100.0); g.set('Dead', False)
        g.set('EnhOn', g.oget(gm, 'EnhOn', GCP))   # CAND75r9: sync Enhanced-mode gate to BP_Diver & MPC_DiveLight!
        g.set('WaterZ', g.oget(gm, 'WaterSurfaceZ', GCP))
        g.set('SpearHidePrev31', -1.0)
        g.call('/Script/Engine.StaticMeshComponent:SetStaticMesh', self=g.get('GunMesh'), NewMesh=g.oget(g.get('W'), 'GunMesh', WDP))
        g.set('MaxFlySpeed', g.expr('SwimSpeed * (1.0 + m)', m=g.oget(gm, 'SpeedModSum', GCP)), CMC, target=g.get('CharacterMovement'))
        d40_ = lambda v: g.pure(KStr + ':Conv_DoubleToString', InDouble=v)   # EQUIP40: effective loadout speed / air in the log (diagnostic only)
        g.call(KS + ':PrintString', InString=cat(g, '[equip40] spd=', d40_(g.oget(gm, 'SpeedModSum', GCP)), ' o2=', d40_(g.oget(gm, 'O2ModSum', GCP)), ' O2Max=', d40_(g.get('O2Max')), ' MaxFlySpeed=', d40_(g.expr('SwimSpeed * (1.0 + m)', m=g.oget(gm, 'SpeedModSum', GCP)))), bPrintToScreen=False, bPrintToLog=True)
        g.set('BreathNext', g.expr('Now + 1.0'))
    g.IF(g.pure(KS + ':IsValid', Object=gm), eq)
    # Die
    g = d_die
    def die():
        g.set('Dead', True)
        g.set('Grabbed', False); g.set('G30Cam', 0.0); g.set('G30Hid', False); g.set('G30Act', False)   # GRAB30: restore camera + gun on death
        g.set('JawsFocus', False); g.set('JawsFocusCam', 0.0); g.set('JawsFocusAct', False)   # R19: restore Jaws focus camera on death
        g.call('/Script/Engine.SceneComponent:K2_SetRelativeLocation', self=g.get('Cam'), NewLocation=g.vec(0.0, 0.0, 31.0), bSweep=False, bTeleport=True)
        g.call('/Script/Engine.SceneComponent:SetVisibility', self=g.get('GunMesh'), bNewVisibility=False, bPropagateToChildren=True)   # R29: hide gun immediately on death so bitten fins dropping animation is 100% unobstructed!
        # DETH19 (B3, original ref 05): no instant EndMission - the world keeps running for DETH19_LINGER s (camera stays at the death spot, the diver tick is off once Dead,
        # remains fall/sink), then the diver tick sends EndMission(fail) -> pause + fail debrief exactly as before
        g.set('DeathR', g.entry('Reason')); g.set('DeadAt', g.now()); g.set('EndSent', False)
        g.oset(g.get('GM'), 'Dying', True, GCP)
        g.call(KS + ':PrintString', InString=g.pure(KStr + ':Concat_StrStr', A='[deth] diver dead, death-camera linger %.1f s, reason ' % DETH19_LINGER, B=g.pure(KStr + ':Conv_IntToString', InInt=g.entry('Reason'))), bPrintToScreen=False, bPrintToLog=True)
    g.IF(g.expr('!Dead'), die)
    # ApplyBite  (FUN_10013ab0)
    g = d_bite
    def bite():
        dmg = g.entry('Dmg')
        g.set('Health', g.pure(KM + ':FMax', A=0.0, B=g.expr('Health - d', d=dmg)))
        g.IF(g.expr('d < 51.0', d=dmg), lambda: g.play(SND('pl_pain01')), lambda: g.play(SND('pl_pain02')))
        def t(a, du): g.set('FlashA', min(a, 128) / 255.0); g.set('FlashDur', min(du, 0.4))   # original tiers (alpha 100/130/160/200, 0.7/1.2/1.7/2.5 s), capped at ~50% / 0.4 s
        g.IF(g.expr('d < 25.0', d=dmg), lambda: t(100, 0.7), lambda: g.IF(g.expr('d < 50.0', d=dmg), lambda: t(130, 1.2), lambda: g.IF(g.expr('d < 75.0', d=dmg), lambda: t(160, 1.7), lambda: t(200, 2.5))))
        g.set('FlashT', g.get('FlashDur'))
        g.call('/Script/Engine.Pawn:AddControllerYawInput', Val=g.pure(KM + ':RandomFloatInRange', Min=-9.0, Max=9.0)); g.call('/Script/Engine.Pawn:AddControllerPitchInput', Val=g.pure(KM + ':RandomFloatInRange', Min=-6.0, Max=-2.5))   # camera jolt
        # CAND75r12: Bite-impact panic flashlight flicker (0.42 s stutter + electrical buzz) when bitten with torch on (Enhanced ONLY!)
        g.IF(g.expr('EnhOn && LightOn'), lambda: (g.set('TorchFlickerUntil12', g.expr('Now + 0.42')), g.play(SND12('sfx_torch_flicker_r12'), 0.72)))
        g.IF(g.expr('Health < 1.0'), lambda: g.call(DCP + ':Die', Reason=2))
    g.IF(g.expr('!Dead'), bite)
    # Resupply (spawn health: oxygen 300, ammo 9999, hitpoints 9999)
    g = d_res
    def res_():   # C3: no resupply for a dead diver (was: the boat refilled HP 0 -> 100 after a fatal bite)
        g.set('O2', g.pure(KM + ':FMin', A=g.get('O2Max'), B=g.expr('O2 + a', a=g.entry('AddO2'))))
        def am():
            g.set('Ammo', g.pure(KM + ':Min', A=g.oget(g.get('W'), 'Ammo', WDP), B=g.expr('Ammo + a', a=g.entry('AddAmmo'))))
            def ammo35_rs():   # AMMO35: AustraliaReef career boat cannot bypass the 2-shot cap
                g.set('Ammo', g.pure(KM + ':Min', A=g.get('Ammo'), B=2))
                g.call(KS + ':PrintString', InString='[ammo35] AustraliaReef career ammo re-capped to 2 after Resupply', bPrintToScreen=False, bPrintToLog=True)
            g.IF(g.expr('c == 5', c=g.oget(g.get('GM'), 'CareerIdx', GCP)), ammo35_rs)
        def am_kn():   # R34: Boat resupply while holding Diving Knife (Y) still refills the stowed primary weapon!
            wa_r = g.oget(g.get('GM'), 'Weapons', GCP)
            def do_ak():
                sw_ = g.pure(KA + ':Array_Get', TargetArray=wa_r, Index=g.get('SavedWIdx27'))['Item']
                g.set('SavedAmmo27', g.pure(KM + ':Min', A=g.oget(sw_, 'Ammo', WDP), B=g.expr('SavedAmmo27 + a', a=g.entry('AddAmmo'))))
                g.IF(g.expr('c == 5', c=g.oget(g.get('GM'), 'CareerIdx', GCP)),
                     lambda: g.set('SavedAmmo27', g.pure(KM + ':Min', A=g.get('SavedAmmo27'), B=2)))
                g.IF(g.expr('SavedWState34 < 0'), lambda: (g.set('SavedWState34', 2), g.set('SavedWTimer34', g.oget(sw_, 'ReloadTimeSec', WDP))))
            g.IF(g.expr('(SavedWIdx27 >= 0) && (SavedWIdx27 < n)', n=g.pure(KA + ':Array_Length', TargetArray=wa_r)), do_ak)
        g.IF(g.expr('Ammo >= 0'), am, lambda: g.IF(g.get('KnifeOn27'), am_kn))
        # R32 (Bug 00308): Resupplies NEVER heal player HP — strictly Air, Ammo & (Random mode) Tools only!
        def rl(): g.set('WState', 2); g.set('WTimer', g.oget(g.get('W'), 'ReloadTimeSec', WDP))
        g.IF(g.expr('WState < 0'), rl)
        # R30: Unlimited Enhanced tool/equipment refills (Flares, Air Bladder, Bait) are ONLY for Random Mode (CareerIdx < 0), NOT Career Mode!
        def refill_tools_rnd30_():
            _etc25 = unreal.load_class(None, ENH19_CLS)
            if _etc25 is not None:
                eta25_ = g.call(GS + ':GetActorOfClass', ActorClass=ENH19_CLS)['ReturnValue']
                def refill_et25_():
                    etc25_ = g.castout(g.cast(eta25_, _etc25, 'Actor', unreal.Actor))
                    g.oset(etc25_, 'NFlare', 3, ENH19_CLS)
                    g.oset(etc25_, 'BladderLeft', 1, ENH19_CLS)
                    g.call(KS + ':PrintString', InString='[resupply] R30 Random-mode BP_EnhTools refilled: NFlare=3 BladderLeft=1', bPrintToScreen=False, bPrintToLog=True)
                g.IF(g.pure(KS + ':IsValid', Object=eta25_), refill_et25_)
            _btp25 = '/Game/Shark/Test29/Fidelity/BP/BP_FidBaitThrower.BP_FidBaitThrower_C'
            _btc25 = unreal.load_class(None, _btp25)
            if _btc25 is not None:
                bta25_ = g.call(GS + ':GetActorOfClass', ActorClass=_btp25)['ReturnValue']
                def refill_bt25_():
                    btc25_ = g.castout(g.cast(bta25_, _btc25, 'Actor', unreal.Actor))
                    g.oset(btc25_, 'NThrow', 0, _btp25)
                    g.call(KS + ':PrintString', InString='[resupply] R30 Random-mode BP_FidBaitThrower refilled: NThrow=0', bPrintToScreen=False, bPrintToLog=True)
                g.IF(g.pure(KS + ':IsValid', Object=bta25_), refill_bt25_)
        g.IF(g.expr('c < 0', c=g.oget(g.get('GM'), 'CareerIdx', GCP)), refill_tools_rnd30_)
        g.play(SND('new_equip_fromboat'))
    g.IF(g.expr('!Dead'), res_)
    # Fire (FUN_10012ba0 / FUN_10014790)
    g = d_fire
    def fire():
        w = g.get('W')
        cl = g.pure('/Script/Engine.SceneComponent:K2_GetComponentLocation', self=g.get('Cam'))
        cr = g.pure('/Script/Engine.Pawn:GetControlRotation')
        fv = g.pure(KM + ':GetForwardVector', InRot=cr)
        sl = g.vadd(cl, g.vmul(fv, 40.0))
        g.set('DepthMul', 1.0)
        def dep():
            # R29 #07: fair depth scaling for piston/pneumatic spearguns (1.0 <= 45ft, 0.88 at 45-90ft, 0.78 deep abyss > 90ft — never halving damage at 35ft!)
            g.IF(g.expr('DepthFt > 90.0'), lambda: g.set('DepthMul', 0.78), lambda: g.IF(g.expr('DepthFt > 45.0'), lambda: g.set('DepthMul', 0.88)))
        g.IF(g.oget(w, 'DepthAffectsDamage', WDP), dep)
        b, tr = spawn(g, Pc, sl, cr)
        c = g.cast(b['ReturnValue'], Pc); sp = g.castout(c)
        g.oset(sp, 'Vel', g.vmul(fv, g.oget(w, 'ProjectileSpeedCmS', WDP)), PCP)
        g.oset(sp, 'Origin', sl, PCP)
        g.oset(sp, 'Range', g.pure(KM + ':FMax', A=g.oget(w, 'RangeCm', WDP), B=150.0), PCP)
        g.oset(sp, 'Direct', g.expr('a * DepthMul', a=g.oget(w, 'ImpactDamage', WDP)), PCP)
        g.oset(sp, 'DotRateV', g.expr('a * DepthMul', a=g.oget(w, 'DotDamagePerSec', WDP)), PCP)
        g.oset(sp, 'DotLen', g.oget(w, 'PoisonDurationSec', WDP), PCP)
        g.oset(sp, 'DotDelay', g.oget(w, 'PoisonDelaySec', WDP), PCP)
        g.oset(sp, 'Falloff', g.oget(w, 'DistanceFalloff', WDP), PCP)
        g.oset(sp, 'Zones', g.oget(w, 'HitZoneMultipliers', WDP), PCP)
        g.oset(sp, 'ImpactSnd', g.oget(w, 'ImpactSound', WDP), PCP)
        g.oset(sp, 'ShooterRef', g.pure(KS + ':GetObjectName', Object=None) and None, PCP) if False else None
        finish(g, b, tr)
        g.call('/Script/Engine.SceneComponent:SetVisibility', self=g.oget(sp, 'Mesh', PCP), bNewVisibility=g.oget(w, 'Ranged', WDP), bPropagateToChildren=False)
        g.IF(g.expr('Ammo > 0'), lambda: g.set('Ammo', g.expr('Ammo - 1')))
        g.set('WState', 1); g.set('WTimer', 1.0)
        g.play(g.oget(w, 'FireSound', WDP))
        # CAND75r8/r9 weapon recoil + distinct weapon-class underwater audio punch (Enhanced mode ONLY!):
        # Band Spearguns -> elastic twang, Pneumatic/Pistol -> pressurized snap, Bangsticks -> concussive boom + heavy kick + muzzle bubbles!
        def fire_enh9():
            wn9_ = g.pure(KS + ':GetObjectName', Object=w)
            is_band9 = g.pure(KStr + ':Contains', SearchIn=wn9_, Substring='bandspear', bUseCase=False, bSearchFromEnd=False)
            def ranged_enh9():
                g.IF(is_band9,
                     lambda: (g.set('Recoil75', 0.85), g.play(SND('cand75_band_twang'), 0.56)),
                     lambda: (g.set('Recoil75', 1.05), g.play(SND('cand75_pneu_snap'), 0.58)))
                g.play(SND12('sfx_spear_cavitate_r12'), 0.40)   # CAND75r12: hydrodynamic spear cavitation zip!
            def melee_enh9():
                def bang_enh9():
                    g.set('Recoil75', 1.35)
                    g.play(SND('cand75_bangstick_boom'), 0.84)
                    g.call('/Script/Engine.Pawn:AddControllerPitchInput', Val=-2.5)
                    bcls9 = g.oget(g.get('GM'), 'G35BubCls', GCP)
                    def mzb9():
                        for k_ in range(3):
                            trb9 = g.pure(KM + ':MakeTransform', Location=g.vadd(sl, g.vmul(g.pure(KM + ':RandomUnitVector'), 14.0)), Scale=g.vec(0.08, 0.08, 0.08))
                            bb9 = g.call(GS + ':BeginDeferredActorSpawnFromClass', ActorClass=bcls9, SpawnTransform=trb9, CollisionHandlingOverride='AlwaysSpawn')
                            g.call(GS + ':FinishSpawningActor', Actor=bb9['ReturnValue'], SpawnTransform=trb9)
                    g.IF(g.pure(KS + ':IsValidClass', Class=bcls9), mzb9)
                g.IF(g.expr('Ammo >= 0'), bang_enh9)   # bangstick/powerhead only (not infinite-ammo knife)
            g.IF(g.oget(w, 'Ranged', WDP), ranged_enh9, melee_enh9)
        g.IF(g.get('EnhOn'), fire_enh9)
    g.IF(g.expr('(WState == 0) && (Ammo != 0)'), fire)
    # BeginPlay
    g = evg(Dbp); g.event('ReceiveBeginPlay')
    gmc = g.cast(g.pure(GS + ':GetGameMode'), GMc, 'Actor', unreal.Actor)
    g.set('GM', g.castout(gmc))
    cm = g.get('CharacterMovement')
    g.call(CMC + ':SetMovementMode', self=cm, NewMovementMode='MOVE_Flying')
    g.set('GravityScale', 0.0, CMC, target=cm)
    g.set('BrakingDecelerationFlying', 400.0, CMC, target=cm)
    g.call(DCP + ':Equip')
    # fix34: HQ caustics (light function on the sun -> seabed, rocks, wrecks, props, sharks, fish, gun; works with RTX off, RT shadows refine it when on)
    g.set('CausI', g.pure(KA + ':Array_Find', TargetArray=g.get('CausLvl'), ItemToFind=g.call(GS + ':GetCurrentLevelName', bRemovePrefixString=True)['ReturnValue']))
    def caus_():
        g.call(GS + ':GetAllActorsOfClass', ActorClass='/Script/Engine.DirectionalLight'); al_ = N(g, g.cur.get_owning_node())
        def each_(el, i):
            def one_():
                mid_ = g.call('/Script/Engine.KismetMaterialLibrary:CreateDynamicMaterialInstance', Parent=g.pure(KA + ':Array_Get', TargetArray=g.get('CausMI'), Index=g.get('CausI'))['Item'])['ReturnValue']
                g.set('CausMID', mid_)
                sd_ = g.pure(KM + ':Multiply_VectorFloat', A=g.pure('/Script/Engine.Actor:GetActorForwardVector', self=el), B=-1.0)
                g.call('/Script/Engine.MaterialInstanceDynamic:SetVectorParameterValue', self=g.get('CausMID'), ParameterName='SunDir', Value=g.pure(KM + ':Conv_VectorToLinearColor', InVec=sd_))
                lc_ = g.oget(g.castout(g.cast(el, unreal.DirectionalLight.static_class(), 'Actor', unreal.Actor)), 'LightComponent', '/Script/Engine.Light')
                g.call('/Script/Engine.LightComponent:SetLightFunctionMaterial', self=lc_, NewLightFunctionMaterial=g.get('CausMID'))
                g.call(KS + ':PrintString', InString=g.pure(KStr + ':Concat_StrStr', A='[caus] HQ caustics on sun, level idx ', B=g.pure(KStr + ':Conv_IntToString', InInt=g.get('CausI'))), bPrintToScreen=False, bPrintToLog=True)
            g.IF(g.expr('i == 0', i=i), one_)
        g.FOREACH(al_['OutActors'], each_)
    g.IF(g.expr('CausI >= 0'), caus_)
    # step5: head lamp on only for profile global.dark_levels (CDO LampLvl)
    g.set('LampI', g.pure(KA + ':Array_Find', TargetArray=g.get('LampLvl'), ItemToFind=g.call(GS + ':GetCurrentLevelName', bRemovePrefixString=True)['ReturnValue']))
    def lamp_():
        g.call('/Script/Engine.SceneComponent:SetVisibility', self=g.get('HeadLamp'), bNewVisibility=True, bPropagateToChildren=False)
        g.call(KS + ':PrintString', InString='[lamp] head lamp on (dark level)', bPrintToScreen=False, bPrintToLog=True)
    g.IF(g.expr('LampI >= 0'), lamp_)
    # S25 F: flashlight key from the controls slot (SharkControls; default F); the light starts off
    def ctl_():
        c_ = g.cast(g.call(GS + ':LoadGameFromSlot', SlotName=DL25.SLOT, UserIndex=0)['ReturnValue'], CTc, 'SaveGame', unreal.SaveGame)
        g.set('CtlSav', g.castout(c_))
        def ix_():
            k_ = g.pure(KA + ':Array_Find', TargetArray=g.get('KeyNames'), ItemToFind=g.oget(g.get('CtlSav'), 'FlashKey', CTP))
            g.IF(g.expr('k >= 0', k=k_), lambda: g.set('FlashIdx', k_))
        g.IF(g.pure(KS + ':IsValid', Object=g.get('CtlSav')), ix_)
    g.IF(g.call(GS + ':DoesSaveGameExist', SlotName=DL25.SLOT, UserIndex=0)['ReturnValue'], ctl_)
    g.set('LightOn', False)
    g.call(KS + ':PrintString', InString=g.pure(KStr + ':Concat_StrStr', A='[light] key ', B=g.pure(KA + ':Array_Get', TargetArray=g.get('KeyNames'), Index=g.get('FlashIdx'))['Item']), bPrintToScreen=False, bPrintToLog=True)
    # Tick
    g = evg(Dbp); ev = g.event('ReceiveTick')
    g.set('Dt', ev['DeltaSeconds']); g.set('Now', g.now())
    def god75_():
        g.set('Health', 100.0); g.set('O2', g.get('O2Max'))
        g.set('Ammo', g.pure(KM + ':Max', A=g.get('Ammo'), B=6))
    g.IF(g.pure(KS + ':IsValid', Object=g.get('GM')), lambda: g.IF(g.oget(g.get('GM'), 'DevGod', GCP), god75_))
    def tick():
        pc = g.pure(GS + ':GetPlayerController', PlayerIndex=0)
        md = g.pure('/Script/Engine.PlayerController:GetInputMouseDelta', self=pc)
        jf_lk_ = b2f(g, g.get('JawsFocus'))
        # R28 Xbox Controller: smooth progressive Right Stick curve (gentle fine aim near center, responsive turn at full deflection) + InvertY28 + LookSens!
        gpa_ = lambda k_: g.pure('/Script/Engine.PlayerController:GetInputAnalogKeyState', self=pc, Key=k_)
        gpx_r = gpa_('Gamepad_RightX'); gpy_r = gpa_('Gamepad_RightY')
        gpx_l = gpa_('Gamepad_LeftX');  gpy_l = gpa_('Gamepad_LeftY')
        inv_s28 = g.pure(KM + ':SelectFloat', A=-1.0, B=1.0, bPickA=g.get('InvertY28'))
        gpy_yaw = g.expr('(0.35 * r + 0.65 * r * abs(r)) * 135.0 * MouseSens * Dt', r=gpx_r)
        # R31 (Bug 00287): Non-inverted Xbox right-stick Y by default (push stick UP = look UP; InvertY28 toggle still flips both Mouse & Xbox!)
        gpy_pit = g.expr('(0.35 * r + 0.65 * r * abs(r)) * iv * 105.0 * MouseSens * Dt', r=gpy_r, iv=inv_s28)
        g.call('/Script/Engine.Pawn:AddControllerYawInput', Val=g.expr('(x * MouseSens + gy) * (1.0 - lk)', x=md['DeltaX'], gy=gpy_yaw, lk=jf_lk_))
        g.call('/Script/Engine.Pawn:AddControllerPitchInput', Val=g.expr('((0.0 - y) * iv * MouseSens + gp) * (1.0 - lk)', y=md['DeltaY'], iv=inv_s28, gp=gpy_pit, lk=jf_lk_))
        g.set('Fwd', g.pure(KM + ':FClamp', Value=g.expr('a - b + ly', a=b2f(g, key(g, 'W')), b=b2f(g, key(g, 'S')), ly=gpy_l), Min=-1.0, Max=1.0))
        g.set('Rgt', g.pure(KM + ':FClamp', Value=g.expr('a - b + lx', a=b2f(g, key(g, 'D')), b=b2f(g, key(g, 'A')), lx=gpx_l), Min=-1.0, Max=1.0))
        g.set('Upv', g.pure(KM + ':FClamp', Value=g.expr('(a + rb) - (b + lb)', a=b2f(g, key(g, 'SpaceBar')), rb=b2f(g, key(g, 'Gamepad_RightShoulder')), b=b2f(g, key(g, 'C')), lb=b2f(g, key(g, 'Gamepad_LeftShoulder'))), Min=-1.0, Max=1.0))
        g.set('L3Boost27', key(g, 'Gamepad_LeftThumbstick'))
        g.IF(g.expr('Grabbed || JawsFocus'), lambda: (g.set('Fwd', 0.0), g.set('Rgt', 0.0), g.set('Upv', 0.0)))   # GRAB29 + R19 Jaws camera focus: freeze swim while locked onto rising jaws
        g.IF(g.expr('JawsFocus && (((Now - JawsFocusT0) > 2.4) || Grabbed || !sv)', sv=g.pure(KS + ':IsValid', Object=g.get('JawsFocusShark'))), lambda: g.set('JawsFocus', False))   # R19 Jaws focus failsafe
        # CAND75r6: PURE TERRIFYING JAWS THRASHING (removed arcade mash-to-escape gimmick!)
        g.IF(g.expr('Grabbed && ((Now - GrabT0) > 3.2)'), lambda: g.set('Grabbed', False))   # GRAB29 failsafe (shark died / was removed mid-hold)
        ga29_ = g.expr('gw29 * max(0.0, 1.0 - (Now - GrabT0) / 2.5)', gw29=b2f(g, g.get('Grabbed')))   # GRAB29: 2.5 s decaying yaw/pitch shake, applied as deltas so the view returns (pin gw29: 'w' collides with BP_Diver member W -> empty MathExpression, smoke 16:55 DIVER FAIL)
        oy29_ = g.expr('a * (1.0 - G35Q) * (3.2 * sin(Now * 29.0) + 1.3 * sin(Now * 47.0)) + gw35 * G35Q * (4.2 * (1.00 * sin(3.14159 * min(1.0, max(0.0, ((Now - GrabT0 - 0.04) - 0.05) / 0.70))) * sin(9.42478 * min(1.0, max(0.0, ((Now - GrabT0 - 0.04) - 0.05) / 0.70))) + 1.00 * sin(3.14159 * min(1.0, max(0.0, ((Now - GrabT0 - 0.04) - 1.15) / 0.70))) * sin(9.42478 * min(1.0, max(0.0, ((Now - GrabT0 - 0.04) - 1.15) / 0.70))) + 0.60 * sin(3.14159 * min(1.0, max(0.0, ((Now - GrabT0 - 0.04) - 2.05) / 0.40))) * sin(9.42478 * min(1.0, max(0.0, ((Now - GrabT0 - 0.04) - 2.05) / 0.40)))) + 0.3 * sin(Now * 23.0))', a=ga29_, gw35=b2f(g, g.get('Grabbed')))   # GWGRAB35: camera rides the heavy shakes
        op29_ = g.expr('a * (1.0 - G35Q) * (2.2 * sin(Now * 37.0 + 1.3) + 0.9 * sin(Now * 53.0)) + gw35 * G35Q * (1.6 * (1.00 * sin(3.14159 * min(1.0, max(0.0, ((Now - GrabT0 - 0.12) - 0.05) / 0.70))) * sin(9.42478 * min(1.0, max(0.0, ((Now - GrabT0 - 0.12) - 0.05) / 0.70))) + 1.00 * sin(3.14159 * min(1.0, max(0.0, ((Now - GrabT0 - 0.12) - 1.15) / 0.70))) * sin(9.42478 * min(1.0, max(0.0, ((Now - GrabT0 - 0.12) - 1.15) / 0.70))) + 0.60 * sin(3.14159 * min(1.0, max(0.0, ((Now - GrabT0 - 0.12) - 2.05) / 0.40))) * sin(9.42478 * min(1.0, max(0.0, ((Now - GrabT0 - 0.12) - 2.05) / 0.40)))) + 2.4 * (min(1.0, max(0.0, (Now - GrabT0) * 40.0)) * max(0.0, 1.0 - (Now - GrabT0) / 0.25) + min(1.0, max(0.0, (Now - GrabT0 - 1.0) * 40.0)) * max(0.0, 1.0 - (Now - GrabT0 - 1.0) / 0.25) + min(1.0, max(0.0, (Now - GrabT0 - 2.0) * 40.0)) * max(0.0, 1.0 - (Now - GrabT0 - 2.0) / 0.25)))', a=ga29_, gw35=b2f(g, g.get('Grabbed')))   # GWGRAB35: pitch jolt per chomp
        g.call('/Script/Engine.Pawn:AddControllerYawInput', Val=g.expr('y - G29OY', y=oy29_)); g.call('/Script/Engine.Pawn:AddControllerPitchInput', Val=g.expr('p - G29OP', p=op29_))
        g.set('G29OY', oy29_); g.set('G29OP', op29_)
        cr = g.pure('/Script/Engine.Pawn:GetControlRotation')
        g.call('/Script/Engine.Pawn:AddMovementInput', WorldDirection=g.pure(KM + ':GetForwardVector', InRot=cr), ScaleValue=g.get('Fwd'))
        g.call('/Script/Engine.Pawn:AddMovementInput', WorldDirection=g.pure(KM + ':GetRightVector', InRot=cr), ScaleValue=g.get('Rgt'))
        g.call('/Script/Engine.Pawn:AddMovementInput', WorldDirection=g.vec(0, 0, 1), ScaleValue=g.get('Upv'))
        g.set('Moving', g.expr('abs(Fwd) + abs(Rgt) + abs(Upv) > 0.0'))
        # surface clamp + R38 (v1.0.8 D1): keep surfaced EyeZ cleanly above wave crests (WaterZ + max(52, WaveAmp * 1.7 + 22)) across ALL 16 maps!
        lb = g.brk(g.loc())
        wa38_ = g.oget(g.get('GM'), 'WaveAmp75', GCP)
        hc38_ = g.expr('max(max(HeadAboveCm, 48.0), min(92.0, wa * 1.7 + 22.0))', wa=wa38_)
        maxz38_ = g.expr('WaterZ + hc - EyeHeight', hc=hc38_)
        def clamp():
            g.call('/Script/Engine.Actor:K2_SetActorLocation', NewLocation=g.vec(lb['X'], lb['Y'], maxz38_), bSweep=False, bTeleport=False)
            vel = g.get('Velocity', '/Script/Engine.MovementComponent'); g.put(vel, 'self', g.get('CharacterMovement'))
            vb = g.brk(vel)
            g.set('Velocity', g.vec(vb['X'], vb['Y'], g.pure(KM + ':FMin', A=vb['Z'], B=0.0)), '/Script/Engine.MovementComponent', target=g.get('CharacterMovement'))
        g.IF(g.expr('z > mz', z=lb['Z'], mz=maxz38_), clamp)
        g.set('EyeZ', g.expr('z + EyeHeight', z=g.brk(g.loc())['Z']))
        # CAND75r7+R38: gentle buoyancy waterline deadzone so eye camera never parks inside wave crests!
        def wl_nudge():
            lb7_ = g.brk(g.loc())
            tgt_z7 = g.pure(KM + ':SelectFloat', A=maxz38_, B=g.expr('WaterZ - 20.0 - EyeHeight'), bPickA=g.expr('EyeZ >= (WaterZ - 4.0)'))
            ez7_ = g.pure(KM + ':FInterpTo', Current=lb7_['Z'], Target=tgt_z7, DeltaTime=g.get('Dt'), InterpSpeed=5.5)
            g.call('/Script/Engine.Actor:K2_SetActorLocation', NewLocation=g.vec(lb7_['X'], lb7_['Y'], ez7_), bSweep=False, bTeleport=False)
            g.set('EyeZ', g.expr('q_z + EyeHeight', q_z=g.brk(g.loc())['Z']))
        g.IF(g.expr('(abs(Upv) < 0.25) && (EyeZ > (WaterZ - 22.0)) && (EyeZ < (WaterZ + hc - 1.0))', hc=hc38_), wl_nudge)
        g.set('AtSurface', g.expr('EyeZ > WaterZ - SurfaceDepthCm'))
        g.set('CamAbove', g.expr('EyeZ > WaterZ'))
        g.set('DepthFt', g.expr('max(0.0, WaterZ - EyeZ) / 30.48'))
        yaw = g.pure(KM + ':BreakRotator', InRot=cr)['Yaw']
        g.set('Heading', yaw)
        g.IF(g.expr('Heading < 0.0'), lambda: g.set('Heading', g.expr('Heading + 360.0')))
        g.call('/Script/Engine.KismetMaterialLibrary:SetScalarParameterValue', Collection=g.get('MPC'), ParameterName='CameraAboveWater', ParameterValue=b2f(g, g.get('CamAbove')))
        # mask-glass FX inputs + CAND75r9 Water-Entry Plunge Splash & Bubble Curtain (Enhanced ONLY!)
        nw_ = g.pure(GS + ':GetTimeSeconds'); dts_ = g.pure(GS + ':GetWorldDeltaSeconds')
        def plunge_enh9():
            g.set('DiveT0', nw_)
            def do_plunge9():
                g.play(SND('cand75_water_plunge'), 0.68)
                bcls_p = g.oget(g.get('GM'), 'G35BubCls', GCP)
                def sp_pb():
                    cl_p = g.pure('/Script/Engine.SceneComponent:K2_GetComponentLocation', self=g.get('Cam'))
                    fv_p = g.pure(KM + ':GetForwardVector', InRot=g.pure('/Script/Engine.Pawn:GetControlRotation'))
                    for _ in range(5):
                        p_b = g.vadd(g.vadd(cl_p, g.vmul(fv_p, 48.0)), g.vmul(g.pure(KM + ':RandomUnitVector'), 26.0))
                        tr_p = g.pure(KM + ':MakeTransform', Location=p_b, Scale=g.vec(0.06, 0.06, 0.06))
                        ba_p = g.call(GS + ':BeginDeferredActorSpawnFromClass', ActorClass=bcls_p, SpawnTransform=tr_p, CollisionHandlingOverride='AlwaysSpawn')
                        g.call(GS + ':FinishSpawningActor', Actor=ba_p['ReturnValue'], SpawnTransform=tr_p)
                g.IF(g.pure(KS + ':IsValidClass', Class=bcls_p), sp_pb)
            g.IF(g.get('EnhOn'), do_plunge9)
        g.IF(g.expr('abs(a - b) > 0.5', a=b2f(g, g.get('CamAbove')), b=b2f(g, g.get('PrevAbove'))), lambda: g.IF(g.get('CamAbove'), lambda: g.set('SurfT0', nw_), plunge_enh9))
        g.set('PrevAbove', g.get('CamAbove'))
        yw_ = g.pure(KM + ':BreakRotator', InRot=g.pure('/Script/Engine.Pawn:GetControlRotation'))['Yaw']
        rt_ = g.pure(KM + ':FClamp', Value=g.expr('abs(d) / (t + 0.001)', d=g.pure(KM + ':NormalizeAxis', Angle=g.expr('a - b', a=yw_, b=g.get('PrevYaw'))), t=dts_), Min=0.0, Max=400.0)
        g.set('TurnS', g.expr('s + (r - s) * k', s=g.get('TurnS'), r=rt_, k=g.pure(KM + ':FClamp', Value=g.expr('t * 8.0', t=dts_), Min=0.0, Max=1.0)))
        g.set('PrevYaw', yw_)
        ab_ = b2f(g, g.get('CamAbove'))
        for pn_, pv_ in (('MaskSurfAge', g.expr('b * (n - s) + (1.0 - b) * 999.0', b=ab_, n=nw_, s=g.get('SurfT0'))), ('MaskDiveAge', g.expr('(1.0 - b) * (n - s) + b * 999.0', b=ab_, n=nw_, s=g.get('DiveT0'))),
                         ('MaskTurn', g.get('TurnS')), ('MaskSwim', g.pure(KM + ':VSize', A=g.pure('/Script/Engine.Actor:GetVelocity')))):
            g.call('/Script/Engine.KismetMaterialLibrary:SetScalarParameterValue', Collection=g.get('MPC'), ParameterName=pn_, ParameterValue=pv_)
        g.call('/Script/Engine.KismetMaterialLibrary:SetScalarParameterValue', Collection=g.get('MPC'), ParameterName='CameraDepthCm', ParameterValue=g.expr('WaterZ - EyeZ'))
        # oxygen (FUN_10012270): drains 1/s only below the surface
        g.IF(g.expr('!AtSurface'), lambda: g.set('O2', g.expr('O2 - Dt')))
        g.IF(g.expr('O2 < 0.0'), lambda: g.call(DCP + ':Die', Reason=1))
        # breathing (FUN_10012800): cycle 1.6+8.4 s, low O2 (<=60 s) 1.6+3.4 s, suffocating <=6.5 s + CAND75r8/r9 tense predator-proximity breathing & visible rising scuba exhaust bubbles (Enhanced ONLY!)
        def breath():
            g.IF(g.expr('O2 <= 6.5'), lambda: (g.play(SND('pl_suffocating')), g.set('BreathNext', g.expr('Now + 5.0'))),
                 lambda: g.IF(g.expr('O2 <= 60.0'), lambda: (g.play(SND('pl_low_o2_breathing')), g.set('BreathNext', g.expr('Now + 5.0'))),
                              lambda: g.IF(g.expr('EnhOn && (NearestDist < 1200.0)'),
                                           lambda: (g.play(SND('cand75_tense_breath'), 0.62), g.set('BreathNext', g.expr('Now + 3.4'))),
                                           lambda: (g.play(SND('pl_breathing')), g.set('BreathNext', g.expr('Now + 10.0'))))))
            def scuba_exh9():
                g.play(SND('cand75_scuba_exhale'), 0.26)
                bcls_e = g.oget(g.get('GM'), 'G35BubCls', GCP)
                def sp_eb():
                    cl_e = g.pure('/Script/Engine.SceneComponent:K2_GetComponentLocation', self=g.get('Cam'))
                    fv_e = g.pure(KM + ':GetForwardVector', InRot=g.pure('/Script/Engine.Pawn:GetControlRotation'))
                    for _ in range(4):
                        p_e = g.vadd(g.vadd(cl_e, g.vmul(fv_e, 40.0)), g.vadd(g.vec(0.0, 0.0, 12.0), g.vmul(g.pure(KM + ':RandomUnitVector'), 14.0)))
                        tr_e = g.pure(KM + ':MakeTransform', Location=p_e, Scale=g.vec(0.048, 0.048, 0.048))
                        ba_e = g.call(GS + ':BeginDeferredActorSpawnFromClass', ActorClass=bcls_e, SpawnTransform=tr_e, CollisionHandlingOverride='AlwaysSpawn')
                        g.call(GS + ':FinishSpawningActor', Actor=ba_e['ReturnValue'], SpawnTransform=tr_e)
                g.IF(g.pure(KS + ':IsValidClass', Class=bcls_e), sp_eb)
            g.IF(g.get('EnhOn'), scuba_exh9)
        g.IF(g.expr('!AtSurface && (Now >= BreathNext)'), breath)
        # CAND75r12: Above-water ocean wind & lapping surface waves when surfaced (0 ft, Enhanced ONLY!)
        g.IF(g.expr('EnhOn && CamAbove && (Now >= SurfWindNext12)'), lambda: (g.play(SND12('sfx_surface_wind_r12'), 0.44), g.set('SurfWindNext12', g.expr('Now + 3.05'))))
        # CAND75r9 Critical Injury (HP < 30, Enhanced ONLY!): subtle exhausted swim slowdown (0.88x) + R27 L3 Fast Swim Boost (1.18x)!
        inj9_ = g.expr('EnhOn && (Health < 30.0) && !Dead')
        g.set('MaxFlySpeed', g.expr('SwimSpeed * (1.0 + m) * (1.0 - 0.12 * q) * (1.0 + 0.18 * bst)', m=g.oget(g.get('GM'), 'SpeedModSum', GCP), q=b2f(g, inj9_), bst=b2f(g, g.get('L3Boost27'))), CMC, target=g.get('CharacterMovement'))
        g.IF(g.expr('q && (Now >= LowHPNext75)', q=inj9_), lambda: (g.play(SND('cand75_lowhp_ring'), 0.44), g.set('LowHPNext75', g.expr('Now + 3.8'))))
        # nearest shark -> heartbeat (300..1300 cm) and spotted-shark bar
        g.set('BestD', 100000.0); g.set('SpottedShark', None)
        g.call(GS + ':GetAllActorsOfClass', ActorClass=Sc.get_path_name()); al = N(g, g.cur.get_owning_node())
        def each(el, i):
            def live():
                d = g.vdist(g.loc(el), g.loc())
                def best():
                    g.set('BestD', d)
                    dirv = g.vnorm(g.vsub(g.loc(el), g.loc()))
                    fv2 = g.pure(KM + ':GetForwardVector', InRot=g.pure('/Script/Engine.Pawn:GetControlRotation'))
                    g.IF(g.expr('(dd < 1500.0) && (c > 0.707)', dd=d, c=g.vdot(dirv, fv2)), lambda: g.set('SpottedShark', el))
                g.IF(g.expr('dd < BestD', dd=d), best)
            g.IF(g.expr('!x', x=g.oget(el, 'Dead', SCP)), live)
        g.FOREACH(al['OutActors'], each)
        g.set('NearestDist', g.get('BestD'))
        def hb():
            # CAND75r12: Visceral deep proximity dread heartbeat in Enhanced mode (accelerating tempo down to 0.48 s); classic pl_heart_beat in Original mode!
            g.IF(g.get('EnhOn'),
                 lambda: (g.play(SND12('sfx_heartbeat_r12'), g.expr('min(0.95, 0.16 + 0.79 * max(0.0, (1750.0 - NearestDist) / 1350.0))')),
                          g.set('HeartNext', g.expr('Now + max(0.48, min(1.02, 0.48 + 0.54 * (NearestDist - 360.0) / 1450.0))'))),
                 lambda: (g.play(SND('pl_heart_beat'), g.expr('min(1.0, 0.14 + 0.86 * max(0.0, (1300.0 - NearestDist) / 1000.0))')),
                          g.set('HeartNext', g.expr('Now + max(0.55, min(1.05, 0.55 + 0.50 * (NearestDist - 400.0) / 900.0))'))))
        g.IF(g.expr('(NearestDist >= 120.0) && (NearestDist <= (1300.0 + 450.0 * e)) && (Now >= HeartNext)', e=b2f(g, g.get('EnhOn'))), hb)
        # weapon cycle: fire -> 1 s lock -> reload_time -> ready ; empty
        g.set('WTimer', g.expr('WTimer - Dt'))
        def lockdone():
            def rel():
                g.set('WState', 2); g.set('WTimer', g.oget(g.get('W'), 'ReloadTimeSec', WDP)); g.play(g.oget(g.get('W'), 'ReloadSound', WDP))
            g.IF(g.expr('Ammo != 0'), rel, lambda: g.set('WState', -1))
        g.IF(g.expr('(WState == 1) && (WTimer <= 0.0)'), lockdone)
        g.IF(g.expr('(WState == 2) && (WTimer <= 0.0)'), lambda: g.set('WState', 0))
        # procedural reload (static gun mesh has no anim): lower + tilt during the first quarter of reload_time, hold while loading, raise in the last quarter; small recoil kick in the 1 s post-fire lock
        rt_ = g.oget(g.get('W'), 'ReloadTimeSec', WDP)
        rs_ = b2f(g, g.expr('WState == 2')); u_ = g.expr('b * (1.0 - t / max(r, 0.01))', b=rs_, t=g.get('WTimer'), r=rt_)
        ea_ = g.pure(KM + ':FClamp', Value=g.expr('u * 4.0', u=u_), Min=0.0, Max=1.0)
        eb_ = g.pure(KM + ':FClamp', Value=g.expr('(1.0 - u) * 4.0', u=u_), Min=0.0, Max=1.0)
        em_ = g.expr('q * min(a, b)', q=rs_, a=ea_, b=eb_)
        es_ = g.expr('m * m * (3.0 - 2.0 * m)', m=em_)
        g.set('Recoil75', g.pure(KM + ':FInterpTo', Current=g.get('Recoil75'), Target=0.0, DeltaTime=g.get('Dt'), InterpSpeed=9.5))   # CAND75r8 spring recoil recovery
        kick_ = g.expr('q * max(0.0, WTimer - 0.7) * 20.0 + Recoil75 * 7.5', q=b2f(g, g.expr('WState == 1')))
        DLG.sway_tick(g, KM, b2f)   # S25 G
        g.call('/Script/Engine.SceneComponent:K2_SetRelativeLocationAndRotation', self=g.get('GunMesh'), NewLocation=g.vec(g.expr('16.0 - 4.0 * s - 0.3 * k - 4.5 * Recoil75 + SwGX', s=es_, k=kick_), g.expr('10.0 - 3.0 * s + SwGY', s=es_), g.expr('0.0 - 10.0 - 22.0 * s + 1.6 * Recoil75 + SwGZ', s=es_)),
               NewRotation=DLG.gun_rot(g, KM, g.pure(KM + ':MakeRotator', Roll=g.expr('30.0 * s - k', s=es_, k=kick_), Pitch=g.expr('1.5 - 10.0 * s + 6.5 * Recoil75', s=es_), Yaw=-92.0)), bSweep=False, bTeleport=False)
        DLG.light_tick(g, KM, b2f)   # S25 G
        # CAND75r12: Bite-impact flashlight flicker stutter (restores cleanly to LightOn once TorchFlickerUntil12 expires!)
        def flk_torch12():
            vis12_ = g.expr('(Now >= TorchFlickerUntil12) || ((s + 0.15) > 0.0)', s=g.pure(KM + ':Sin', A=g.expr('Now * 52.0')))
            g.call('/Script/Engine.SceneComponent:SetVisibility', self=g.get('DiveLight'), bNewVisibility=vis12_, bPropagateToChildren=False)
            g.call('/Script/Engine.SceneComponent:SetVisibility', self=g.get('DiveBeam'), bNewVisibility=vis12_, bPropagateToChildren=False)
        g.IF(g.expr('EnhOn && LightOn && (Now < TorchFlickerUntil12 + 0.15)'), flk_torch12)
        # R31 (Bug 00292): Hide spear tip in speargun viewmodel when out of ammo (or during post-fire lock)!
        def upd_spear_hide31():
            sh_val31_ = b2f(g, g.expr('rg && ((Ammo == 0) || (WState == 1))', rg=g.oget(g.get('W'), 'Ranged', WDP)))
            g.IF(g.expr('abs(a - SpearHidePrev31) > 0.01', a=sh_val31_), lambda: (
                g.call('/Script/Engine.MeshComponent:SetScalarParameterValueOnMaterials', self=g.get('GunMesh'), ParameterName='SpearHide', ParameterValue=sh_val31_),
                g.set('SpearHidePrev31', sh_val31_),
            ))
        g.IF(g.pure(KS + ':IsValid', Object=g.get('W')), upd_spear_hide31)
        rt_ax27 = g.pure('/Script/Engine.PlayerController:GetInputAnalogKeyState', self=pc, Key='Gamepad_RightTriggerAxis')
        lmb = g.expr('k || SimLMB || (rt > 0.35) || rtb', k=key(g, 'LeftMouseButton'), rt=rt_ax27, rtb=key(g, 'Gamepad_RightTrigger'))   # UIC31 + R27 Xbox RT Fire
        rmb_dn31 = key(g, 'RightMouseButton')
        gpy_dn27 = key(g, 'Gamepad_FaceButton_Top')
        # R31 Grab Counterattack Escape: While Grabbed, pressing Shoot (LMB/RT) OR Knife (RMB/Y) immediately counterattacks GrabShark & breaks free for reduced damage!
        def grab_counter31(use_knife):
            def do_gc31():
                gsc31_ = g.cast(g.get('GrabShark'), Sc, 'Actor', unreal.Actor)
                gso31_ = g.castout(gsc31_)
                gsl31_ = g.loc(g.get('GrabShark'))
                def gc_knife31():
                    g.call(SCP + ':TakeHit', self=gso31_, Dir=22.0, DRate=0.0, DLen=0.0, DDelay=0.0, HitLoc=gsl31_, UseZones=False)
                    w_a31_ = g.oget(g.get('GM'), 'Weapons', GCP)
                    g.IF(g.expr('n > 0', n=g.pure(KA + ':Array_Length', TargetArray=w_a31_)), lambda: g.play(g.oget(g.pure(KA + ':Array_Get', TargetArray=w_a31_, Index=0)['Item'], 'FireSound', WDP)))
                    g.call(KS + ':PrintString', InString='[grab31] knife counterattack escape', bPrintToScreen=False, bPrintToLog=True)
                def gc_weapon31():
                    w31_ = g.get('W')
                    g.call(SCP + ':TakeHit', self=gso31_, Dir=g.oget(w31_, 'ImpactDamage', WDP), DRate=g.oget(w31_, 'DotDamagePerSec', WDP), DLen=g.oget(w31_, 'PoisonDurationSec', WDP), DDelay=g.oget(w31_, 'PoisonDelaySec', WDP), HitLoc=gsl31_, UseZones=False)
                    g.IF(g.expr('Ammo > 0'), lambda: g.set('Ammo', g.expr('Ammo - 1')))
                    g.set('WState', 1); g.set('WTimer', 1.0)
                    g.play(g.oget(w31_, 'FireSound', WDP))
                    g.call(KS + ':PrintString', InString='[grab31] weapon counterattack escape', bPrintToScreen=False, bPrintToLog=True)
                if use_knife:
                    gc_knife31()
                else:
                    g.IF(g.expr('(Ammo != 0) && v', v=g.pure(KS + ':IsValid', Object=g.get('W'))), gc_weapon31, gc_knife31)
            g.IF(g.pure(KS + ':IsValid', Object=g.get('GrabShark')), do_gc31)
        g.IF(g.expr('a && !LMBPrev', a=lmb), lambda: g.IF(g.get('Grabbed'), lambda: grab_counter31(False), lambda: g.call(DCP + ':Fire')))
        g.set('LMBPrev', lmb)
        # R27 Xbox LT / RMB Secondary Aim Zoom (during Grabbed, RMB triggers Knife Counterattack Escape!)
        lt_ax27 = g.pure('/Script/Engine.PlayerController:GetInputAnalogKeyState', self=pc, Key='Gamepad_LeftTriggerAxis')
        g.IF(g.expr('Grabbed && r && !RMBPrev31', r=rmb_dn31), lambda: grab_counter31(True))
        g.set('RMBPrev31', rmb_dn31)
        aim_on27 = g.expr('!Grabbed && (rmb || (lt > 0.35) || ltb)', rmb=rmb_dn31, lt=lt_ax27, ltb=key(g, 'Gamepad_LeftTrigger'))
        g.set('LTZoom27', g.pure(KM + ':FInterpTo', Current=g.get('LTZoom27'), Target=b2f(g, aim_on27), DeltaTime=g.get('Dt'), InterpSpeed=8.0))
        g.call('/Script/Engine.CameraComponent:SetFieldOfView', self=g.get('Cam'), InFieldOfView=g.expr('BaseFov34 - 10.0 * LTZoom27'))
        # R27+R34 Xbox Y = Switch to Diving Knife (preserves reload state & empty status so Y cannot instant-reload or show green when out of ammo!)
        def tog_knife27():
            w_arr27 = g.oget(g.get('GM'), 'Weapons', GCP)
            def to_knife():
                g.set('SavedAmmo27', g.get('Ammo')); g.set('SavedWState34', g.get('WState')); g.set('SavedWTimer34', g.get('WTimer')); g.set('KnifeOn27', True)
                kn_w = g.pure(KA + ':Array_Get', TargetArray=w_arr27, Index=0)['Item']
                g.set('W', kn_w); g.set('Ammo', -1); g.set('WState', 0); g.set('WTimer', 0.0); g.set('SpearHidePrev31', -1.0)
                g.call('/Script/Engine.StaticMeshComponent:SetStaticMesh', self=g.get('GunMesh'), NewMesh=g.oget(kn_w, 'GunMesh', WDP))
                g.call(DCP + ':ShowMsg', Text='DIVING KNIFE', Secs=1.4)
                g.play(SND('int_click'), 0.35)
            def to_gun():
                g.set('KnifeOn27', False)
                gn_w = g.pure(KA + ':Array_Get', TargetArray=w_arr27, Index=g.get('SavedWIdx27'))['Item']
                g.set('W', gn_w); g.set('Ammo', g.get('SavedAmmo27')); g.set('SpearHidePrev31', -1.0)
                g.IF(g.expr('SavedAmmo27 == 0'),
                     lambda: (g.set('WState', -1), g.set('WTimer', 0.0)),
                     lambda: g.IF(g.expr('SavedWState34 > 0'),
                                  lambda: (g.set('WState', 2), g.set('WTimer', g.pure(KM + ':FMax', A=g.get('SavedWTimer34'), B=g.expr('r * 0.5', r=g.oget(gn_w, 'ReloadTimeSec', WDP))))),
                                  lambda: (g.set('WState', 0), g.set('WTimer', 0.0))))
                g.call('/Script/Engine.StaticMeshComponent:SetStaticMesh', self=g.get('GunMesh'), NewMesh=g.oget(gn_w, 'GunMesh', WDP))
                g.call(DCP + ':ShowMsg', Text=g.oget(gn_w, 'ShortName', WDP), Secs=1.4)
                g.play(SND('int_click'), 0.35)
            g.IF(g.expr('n > 1', n=g.pure(KA + ':Array_Length', TargetArray=w_arr27)), lambda: g.IF(g.get('KnifeOn27'), to_gun, to_knife))
        g.IF(g.expr('k && !GPYPrev27', k=gpy_dn27), lambda: g.IF(g.get('Grabbed'), lambda: grab_counter31(True), tog_knife27)); g.set('GPYPrev27', gpy_dn27)
        # R27 Xbox X = Use Selected Tool (BP_EnhTools:Press or BP_FidBaitThrower:Throw)
        gpx_dn27 = key(g, 'Gamepad_FaceButton_Left')
        _etc_gp27 = unreal.load_class(None, ENH19_CLS)
        _btp_gp27 = '/Game/Shark/Test29/Fidelity/BP/BP_FidBaitThrower.BP_FidBaitThrower_C'
        _btc_gp27 = unreal.load_class(None, _btp_gp27)
        def use_tool_gp27():
            if _etc_gp27 is not None:
                et_a = g.call(GS + ':GetActorOfClass', ActorClass=ENH19_CLS)['ReturnValue']
                def do_et():
                    g.call(ENH19_CLS + ':Press', self=g.castout(g.cast(et_a, _etc_gp27, 'Actor', unreal.Actor)))
                def fb_bt():
                    if _btc_gp27 is not None:
                        bt_a = g.call(GS + ':GetActorOfClass', ActorClass=_btp_gp27)['ReturnValue']
                        g.IF(g.pure(KS + ':IsValid', Object=bt_a), lambda: g.call(_btp_gp27 + ':Throw', self=g.castout(g.cast(bt_a, _btc_gp27, 'Actor', unreal.Actor))))
                g.IF(g.pure(KS + ':IsValid', Object=et_a), do_et, fb_bt)
        g.IF(g.expr('k && !GPXPrev27', k=gpx_dn27), use_tool_gp27); g.set('GPXPrev27', gpx_dn27)
        # R27 Xbox D-Pad Left / Right = Cycle Tool (0=BAIT, 1=FLARE, 2=AIR BLADDER)
        dpl_27 = key(g, 'Gamepad_DPad_Left'); dpr_27 = key(g, 'Gamepad_DPad_Right')
        def cyc_tool27(step_i):
            if _etc_gp27 is not None:
                et_a = g.call(GS + ':GetActorOfClass', ActorClass=ENH19_CLS)['ReturnValue']
                def do_cyc():
                    et_o = g.castout(g.cast(et_a, _etc_gp27, 'Actor', unreal.Actor))
                    nt_ = g.pure(KM + ':Percent_IntInt', A=g.expr('t + %d' % step_i, t=g.oget(et_o, 'Tool', ENH19_CLS)), B=3)
                    g.oset(et_o, 'Tool', nt_, ENH19_CLS)
                    lbl_t = g.pure(KM + ':SelectString', A='TOOL: BAIT', B=g.pure(KM + ':SelectString', A='TOOL: FLARE', B='TOOL: AIR BLADDER', bPickA=g.expr('t == 1', t=nt_)), bPickA=g.expr('t == 0', t=nt_))
                    g.call(DCP + ':ShowMsg', Text=lbl_t, Secs=1.4); g.play(SND('int_click'), 0.30)
                g.IF(g.pure(KS + ':IsValid', Object=et_a), do_cyc)
        g.IF(g.expr('k && !DPLPrev27', k=dpl_27), lambda: cyc_tool27(2)); g.set('DPLPrev27', dpl_27)
        g.IF(g.expr('k && !DPRPrev27', k=dpr_27), lambda: cyc_tool27(1)); g.set('DPRPrev27', dpr_27)
        # R30: Xbox Right Thumbstick Click (RS) = Toggle Dive Flashlight!
        rs_30 = key(g, 'Gamepad_RightThumbstick')
        g.IF(g.expr('k && !GPRSPrev30', k=rs_30), lambda: g.call(DCP + ':ToggleLight')); g.set('GPRSPrev30', rs_30)
        # R30: Xbox A / D-Pad Down = Interact with Boat via TryResupply29 (enforces Career 1-use limit!) or Manual Reload!
        gpa_27 = key(g, 'Gamepad_FaceButton_Bottom'); dpd_27 = key(g, 'Gamepad_DPad_Down')
        def act_a_27():
            ba_27 = g.call(GS + ':GetActorOfClass', ActorClass=Bc.get_path_name())['ReturnValue']
            def chk_boat_a():
                def do_boat_try30():
                    bc30_ = g.cast(ba_27, Bc, 'Actor', unreal.Actor)
                    self_d30 = g.castout(g.cast(g.pure('/Script/Engine.ActorComponent:GetOwner', self=g.get('Cam')), Dc, 'Actor', unreal.Actor))
                    g.call(CP('BP_ResupplyBoat') + ':TryResupply29', self=g.castout(bc30_), Dv=self_d30)
                g.IF(g.expr('(d < 420.0) && (EyeZ >= (WaterZ - 160.0))', d=g.vdist(g.loc(ba_27), g.loc())),
                     do_boat_try30,
                     lambda: g.IF(g.expr('(WState == 0) && (Ammo > 0)'), lambda: (g.set('WState', 2), g.set('WTimer', g.oget(g.get('W'), 'ReloadTimeSec', WDP)), g.play(g.oget(g.get('W'), 'ReloadSound', WDP)))))
            g.IF(g.pure(KS + ':IsValid', Object=ba_27), chk_boat_a,
                 lambda: g.IF(g.expr('(WState == 0) && (Ammo > 0)'), lambda: (g.set('WState', 2), g.set('WTimer', g.oget(g.get('W'), 'ReloadTimeSec', WDP)), g.play(g.oget(g.get('W'), 'ReloadSound', WDP)))))
        g.IF(g.expr('(a && !GPAPrev27) || (d && !DPDPrev27)', a=gpa_27, d=dpd_27), act_a_27)
        g.set('GPAPrev27', gpa_27); g.set('DPDPrev27', dpd_27)
        # S25 F: dive flashlight on its rebindable key (KeyNames[FlashIdx], default F; G stays free for throwables)
        pcl_ = g.pure(GS + ':GetPlayerController', PlayerIndex=0)
        for i_, k_ in enumerate(DL25.names()):
            g.IF(g.expr('FlashIdx == %d' % i_), lambda k_=k_: g.IF(g.pure('/Script/Engine.PlayerController:WasInputKeyJustPressed', self=pcl_, Key=k_), lambda: g.call(DCP + ':ToggleLight')))
        g.set('FlashT', g.expr('max(0.0, FlashT - Dt)'))
        # GRAB30: grab camera beside the jaw (blend G30Cam), gun hidden while held   # GRAB31M: camera pulled in close to the mouth
        gs30_ = b2f(g, g.pure(KM + ':BooleanAND', A=g.get('Grabbed'), B=g.pure(KS + ':IsValid', Object=g.get('GrabShark'))))
        g.set('G30Cam', g.pure(KM + ':FInterpTo', Current=g.get('G30Cam'), Target=gs30_, DeltaTime=g.get('Dt'), InterpSpeed=6.0))
        g.IF(g.expr('Grabbed && !G30Hid'), lambda: (g.call('/Script/Engine.SceneComponent:SetVisibility', self=g.get('GunMesh'), bNewVisibility=False, bPropagateToChildren=True), g.set('G30Hid', True)))
        g.IF(g.expr('!Grabbed && G30Hid'), lambda: (g.call('/Script/Engine.SceneComponent:SetVisibility', self=g.get('GunMesh'), bNewVisibility=True, bPropagateToChildren=True), g.set('G30Hid', False)))
        def cam30():
            eye30 = g.vadd(g.loc(), g.vec(0.0, 0.0, 31.0))
            tg30 = g.vadd(g.vadd(g.vadd(g.get('G30Head'), g.vmul(g.get('G30F'), g.expr('max(46.0, 0.22 * G30HL)'))), g.vmul(g.get('G30R'), g.expr('0.03 * G30HL'))), g.vmul(g.get('G30U'), g.expr('(0.0 - 0.02) * G30HL')))   # GRAB31M: close to the mouth (was R max(150, 0.9 HL), U 60, F +120)
            tr30 = g.call(KS + ':LineTraceSingle', Start=eye30, End=tg30, TraceChannel='TraceTypeQuery1', bTraceComplex=True, DrawDebugType='None', bIgnoreSelf=True)
            hb30 = g.pure(GS + ':BreakHitResult', Hit=tr30['OutHit'])
            bk30 = g.pure(KM + ':BooleanAND', A=tr30['ReturnValue'], B=g.pure(KM + ':Not_PreBool', A=g.pure(KM + ':EqualEqual_ObjectObject', A=hb30['HitActor'], B=g.get('GrabShark'))))   # rock only, never the shark
            cl30 = g.pure(KM + ':SelectVector', A=g.vadd(hb30['Location'], g.vmul(g.vnorm(g.vsub(eye30, tg30)), 25.0)), B=tg30, bPickA=bk30)
            cw30_raw = g.pure(KM + ':VLerp', A=eye30, B=cl30, Alpha=g.get('G30Cam'))
            # R27 #09: Keep grab camera strictly >= seabed + 65 cm so Meg grab never clips camera below terrain!
            tr30_fl = g.call(KS + ':LineTraceSingle', Start=g.vadd(cw30_raw, g.vec(0.0, 0.0, 320.0)), End=g.vsub(cw30_raw, g.vec(0.0, 0.0, 600.0)), TraceChannel='TraceTypeQuery1', bTraceComplex=True, DrawDebugType='None', bIgnoreSelf=True)
            hb30_fl = g.pure(GS + ':BreakHitResult', Hit=tr30_fl['OutHit'])
            fl30_z = g.brk(hb30_fl['Location'])['Z']
            cwb30_ = g.brk(cw30_raw)
            cw30 = g.pure(KM + ':SelectVector', A=g.vec(cwb30_['X'], cwb30_['Y'], g.expr('max(z, f + 65.0)', z=cwb30_['Z'], f=fl30_z)), B=cw30_raw, bPickA=tr30_fl['ReturnValue'])
            g.call('/Script/Engine.SceneComponent:K2_SetWorldLocation', self=g.get('Cam'), NewLocation=cw30, bSweep=False, bTeleport=True)
            cr30 = g.pure('/Script/Engine.Pawn:GetControlRotation')
            nr30 = g.pure(KM + ':RInterpTo', Current=cr30, Target=g.pure(KM + ':FindLookAtRotation', Start=cw30, Target=g.get('G30Head')), DeltaTime=g.get('Dt'), InterpSpeed=8.0)
            g.call('/Script/Engine.Controller:SetControlRotation', self=pc, NewRotation=g.pure(KM + ':RLerp', A=cr30, B=nr30, Alpha=g.get('G30Cam'), bShortestPath=True))   # ga29 shake inputs still add on top
            g.set('G30Act', True)
        def unc30():
            g.call('/Script/Engine.SceneComponent:K2_SetRelativeLocation', self=g.get('Cam'), NewLocation=g.vec(0.0, 0.0, 31.0), bSweep=False, bTeleport=True); g.set('G30Act', False)
        g.IF(g.expr('G30Cam > 0.002'), cam30, lambda: g.IF(g.get('G30Act'), unc30))
        # R19 Jaws Poster Pre-Impact Camera Focus (~1.0s before impact): whip player gaze downward onto surging Great White's wide-open jaws, then hand off seamlessly to GWGRAB35 or restore cleanly!
        jf19_ = b2f(g, g.pure(KM + ':BooleanAND', A=g.get('JawsFocus'), B=g.pure(KM + ':BooleanAND', A=g.pure(KM + ':Not_PreBool', A=g.get('Grabbed')), B=g.pure(KS + ':IsValid', Object=g.get('JawsFocusShark')))))
        g.set('JawsFocusCam', g.pure(KM + ':FInterpTo', Current=g.get('JawsFocusCam'), Target=jf19_, DeltaTime=g.get('Dt'), InterpSpeed=9.0))
        def cam19_jaws():
            eye19 = g.vadd(g.loc(), g.vec(0.0, 0.0, 31.0)); eb19 = g.brk(eye19)
            tz19 = g.pure(KM + ':FMin', A=eb19['Z'], B=g.expr('WaterZ - 18.0'))
            cw19 = g.pure(KM + ':VLerp', A=eye19, B=g.vec(eb19['X'], eb19['Y'], tz19), Alpha=g.get('JawsFocusCam'))
            g.call('/Script/Engine.SceneComponent:K2_SetWorldLocation', self=g.get('Cam'), NewLocation=cw19, bSweep=False, bTeleport=True)
            cr19 = g.pure('/Script/Engine.Pawn:GetControlRotation')
            lk19_ = g.pure(KM + ':BreakRotator', InRot=g.pure(KM + ':FindLookAtRotation', Start=cw19, Target=g.get('JawsFocusHead')))
            sr19_ = g.pure(KM + ':BreakRotator', InRot=g.pure('/Script/Engine.Actor:K2_GetActorRotation', self=g.get('JawsFocusShark')))
            # R21: Lock camera Yaw to SharkYaw + 180 deg so shark dorsal/snout/upper jaw is ALWAYS on TOP of screen (matching player front) — NEVER upside down!
            tgt19_ = g.pure(KM + ':MakeRotator', Roll=0.0, Pitch=g.pure(KM + ':FClamp', Value=lk19_['Pitch'], Min=-83.0, Max=-30.0), Yaw=g.expr('y + 180.0', y=sr19_['Yaw']))
            nr19 = g.pure(KM + ':RInterpTo', Current=cr19, Target=tgt19_, DeltaTime=g.get('Dt'), InterpSpeed=12.0)
            g.call('/Script/Engine.Controller:SetControlRotation', self=pc, NewRotation=g.pure(KM + ':RLerp', A=cr19, B=nr19, Alpha=g.get('JawsFocusCam'), bShortestPath=True))
            g.set('JawsFocusAct', True)
        def unc19_jaws():
            g.call('/Script/Engine.SceneComponent:K2_SetRelativeLocation', self=g.get('Cam'), NewLocation=g.vec(0.0, 0.0, 31.0), bSweep=False, bTeleport=True); g.set('JawsFocusAct', False)
        g.IF(g.expr('(JawsFocusCam > 0.002) && (G30Cam <= 0.002)'), cam19_jaws, lambda: g.IF(g.expr('JawsFocusAct && !G30Act && (G30Cam <= 0.002)'), unc19_jaws))
        # aim bob: idle +-0.5 at 0.4/s, moving +-2 at 2/s (FUN_10012270)
        g.set('Bob', g.expr('Bob + BobDir * Dt * (0.4 + 1.6 * m)', m=b2f(g, g.get('Moving'))))
        g.IF(g.expr('(Bob > 0.5 + 1.5 * m) && (BobDir > 0.0)', m=b2f(g, g.get('Moving'))), lambda: g.set('BobDir', -1.0))
        g.IF(g.expr('(Bob < 0.0 - 0.5 - 1.5 * m) && (BobDir < 0.0)', m=b2f(g, g.get('Moving'))), lambda: g.set('BobDir', 1.0))
        rb = g.pure(KM + ':BreakRotator', InRot=g.pure('/Script/Engine.Pawn:GetControlRotation'))
        g.call('/Script/Engine.Controller:SetControlRotation', self=pc, NewRotation=g.pure(KM + ':MakeRotator', Roll=g.expr('Bob * 0.5'), Pitch=rb['Pitch'], Yaw=rb['Yaw']))
    g.IF(g.expr('(m == 2) && !Dead', m=g.oget(g.get('GM'), 'MatchState', GCP)), tick)
    def deth19_end():   # DETH19: linger over -> fail debrief (EndMission pauses + debrief as before)
        g.set('EndSent', True)
        g.call(KS + ':PrintString', InString='[deth] linger done -> EndMission fail', bPrintToScreen=False, bPrintToLog=True)
        g.call(GCP + ':EndMission', self=g.get('GM'), Win=False, Reason=g.get('DeathR'))
    lg19 = g.expr('Now - DeadAt >= %.2f' % DETH19_LINGER)
    g.IF(g.expr('(m == 2) && Dead && !EndSent && x', m=g.oget(g.get('GM'), 'MatchState', GCP), x=lg19), deth19_end)
    BEL.compile_blueprint(Dbp)
    log('Diver errors', errors(Dbp))
except Exception:
    log('DIVER FAIL', traceback.format_exc())
# ============ 4. Shark AI (FUN_10009b50 tick, FUN_100142f0 scoring, FUN_10027c60 patrol, FUN_10013ab0 bite)
try:
    def meghold30():   # CAND75 STEALTH MEG: lurks deep in the dark murk for 10-20s waiting for a surprise ambush!
        g.set('Behaviour', 9); g.set('MegHoldT', g.expr('Now + 10.0 + 10.0 * r', r=g.pure(KM + ':RandomFloat'))); g.set('MegPick', True); g.set('NextRetarget', 0.0); g.set('InspT', -100.0); g.set('AtkVar', 0); g.set('RiseOn', False); g.set('ApprMode', 0)
        g.call(KS + ':PrintString', InString=cat(g, '[meg30] stealth hold s ', g.pure(KStr + ':Conv_DoubleToString', InDouble=g.expr('MegHoldT - Now'))), bPrintToScreen=False, bPrintToLog=True)
    def megpeel30():   # CAND75 STEALTH MEG: after an ambush pass, dive deep back into the dark abyss (~42 m away, -7.5 m down) for 9-14 s!
        fp_ = g.brk(g.pure('/Script/Engine.Actor:GetActorForwardVector')); lp_ = g.pure(KM + ':Sqrt', A=g.expr('x * x + y * y + 0.0001', x=fp_['X'], y=fp_['Y']))
        sp_ = g.pure(KM + ':SelectFloat', A=1.0, B=-1.0, bPickA=g.expr('YawVel >= 0.0'))
        g.set('Behaviour', 7); g.set('AwayUntil', g.expr('Now + 9.0 + 5.0 * r', r=g.pure(KM + ':RandomFloat'))); g.set('NextRetarget', 0.0)
        g.set('AwayGoal', g.vadd(g.loc(), g.vec(g.expr('(x * 3600.0 - y * s * 2200.0) / l', x=fp_['X'], y=fp_['Y'], s=sp_, l=lp_), g.expr('(y * 3600.0 + x * s * 2200.0) / l', x=fp_['X'], y=fp_['Y'], s=sp_, l=lp_), -750.0)))
        g.call(KS + ':PrintString', InString=cat(g, '[meg30] deep peel'), bPrintToScreen=False, bPrintToLog=True)
    # InitSpecies: HP uniform(hp_min,max), speed = speed_min*100 * diff mult, scale uniform(scale)
    g = s_init
    sp = g.get('Species')
    def ini():
        g.set('HPMax', g.pure(KM + ':RandomFloatInRange', Min=g.oget(sp, 'HitPointsMin', SDP), Max=g.oget(sp, 'HitPointsMax', SDP)))
        g.set('HP', g.get('HPMax'))
        gmm = g.call(GCP + ':SharkSpeedMult', self=g.get('GM'), _exec=False)
        g.set('Speed', g.expr('a * m', a=g.oget(sp, 'SpeedMinCmS', SDP), m=gmm['M']))
        g.set('YawRate', g.oget(sp, 'YawRateDegPerSec', SDP)); g.set('PitchRate', g.oget(sp, 'PitchRateDegPerSec', SDP))
        g.set('ScaleK', g.pure(KM + ':RandomFloatInRange', Min=g.oget(sp, 'ScaleMin', SDP), Max=g.oget(sp, 'ScaleMax', SDP)))
        g.call('/Script/Engine.Actor:SetActorScale3D', NewScale3D=g.vec(g.get('ScaleK'), g.get('ScaleK'), g.get('ScaleK')))
        g.set('BiteDamage', g.pure(KM + ':RandomFloatInRange', Min=g.oget(sp, 'BiteDamageMin', SDP), Max=g.oget(sp, 'BiteDamageMax', SDP)))
        # R31 Exact 3-Difficulty Bites-to-Kill (100 HP diver):
        #   Small (lemon/blue/wtip): Easy 20.5 (5 bites), Med 25.5 (4 bites), Hard 34.5 (3 bites)
        #   Medium (mako/bull/hammer): Easy 22.5, Med 29.5, Hard 41.0
        #   Large (tiger/white/megalodon): Easy 25.5 (4 bites), Med 34.5 (3 bites), Hard 50.5 (2 bites)
        di31_ = g.pure(KM + ':Round', A=g.oget(g.get('GM'), 'Difficulty', GCP))
        spn31_b = g.pure(KS + ':GetObjectName', Object=sp)
        bd_sm31_ = g.pure(KM + ':SelectFloat', A=20.5, B=g.pure(KM + ':SelectFloat', A=25.5, B=34.5, bPickA=g.expr('d == 1', d=di31_)), bPickA=g.expr('d <= 0', d=di31_))
        bd_md31_ = g.pure(KM + ':SelectFloat', A=22.5, B=g.pure(KM + ':SelectFloat', A=29.5, B=41.0, bPickA=g.expr('d == 1', d=di31_)), bPickA=g.expr('d <= 0', d=di31_))
        bd_lg31_ = g.pure(KM + ':SelectFloat', A=25.5, B=g.pure(KM + ':SelectFloat', A=34.5, B=50.5, bPickA=g.expr('d == 1', d=di31_)), bPickA=g.expr('d <= 0', d=di31_))
        g.set('BiteDamage', bd_md31_)
        for k_s31 in ('lemon', 'blue', 'wtip'):
            g.IF(g.pure(KStr + ':Contains', SearchIn=spn31_b, Substring=k_s31, bUseCase=False, bSearchFromEnd=False), lambda: g.set('BiteDamage', bd_sm31_))
        for k_l31 in ('tiger', 'white_shark', 'white_var', 'megalodon'):
            g.IF(g.pure(KStr + ':Contains', SearchIn=spn31_b, Substring=k_l31, bUseCase=False, bSearchFromEnd=False), lambda: g.set('BiteDamage', bd_lg31_))
        g.set('AttackDist', g.oget(sp, 'AttackDistanceCm', SDP))
        g.set('AvoidR', g.oget(sp, 'AvoidRadiusCm', SDP))   # fix39: klaustrofobie radius (cm)

        # R19: Distinct Small vs. Large Shark Combat Identity + per-species temperament
        # Small (blue, lemon, wtip, mako): fast, agile, tighter turn radius, evasive, lower HP, crisp hit flinch/retreat
        # Large (bull, hammer, tiger, white, megalodon): heavier HP/composure, intimidating burst, ambush from below/flanks/murk, deadlier strikes!
        g.set('Bold', 0.6); g.set('FleeK', 1.0); g.set('RoamK', 1.0); g.set('StalkK', 1.0); g.set('StalkRadK', 1.0); g.set('DisengageK', 1.0); g.set('PBelow', 0.3); g.set('PCover', 0.3)
        g.set('IsSmall', False); g.set('IsLarge', False); g.set('IsWhite', False); g.set('FlinchAmp', 0.65)
        spn20 = g.pure(KS + ':GetObjectName', Object=sp)
        def tmp20(key, t):
            g.IF(g.pure(KStr + ':Contains', SearchIn=spn20, Substring=key, bUseCase=False, bSearchFromEnd=False),
                 lambda: (g.set('Bold', t[0]), g.set('FleeK', t[1]), g.set('RoamK', t[2]), g.set('StalkK', t[3]), g.set('PBelow', t[4]), g.set('PCover', t[5])))
        for k20, t20 in (('blue', (0.48, 1.15, 1.1, 1.25, 0.20, 0.15)), ('bull', (0.95, 0.55, 0.65, 0.75, 0.40, 0.45)), ('hammer', (0.55, 1.15, 1.20, 1.05, 0.45, 0.35)),
                         ('lemon', (0.52, 1.10, 1.0, 1.05, 0.20, 0.45)), ('mako', (0.75, 0.95, 0.85, 0.85, 0.40, 0.10)), ('mega', (1.00, 0.45, 0.60, 0.80, 0.65, 0.15)),
                         ('tiger', (0.78, 0.75, 0.95, 1.15, 0.45, 0.45)), ('white', (0.88, 0.65, 0.75, 0.95, 0.72, 0.20)), ('wtip', (0.78, 0.90, 0.75, 0.85, 0.25, 0.15))):
            tmp20(k20, t20)
        for ks19 in ('blue', 'lemon', 'wtip', 'mako'):
            g.IF(g.pure(KStr + ':Contains', SearchIn=spn20, Substring=ks19, bUseCase=False, bSearchFromEnd=False), lambda: (g.set('IsSmall', True), g.set('FlinchAmp', 1.0)))
        for kl19 in ('bull', 'hammer', 'tiger', 'white_shark', 'white_var', 'mega'):
            g.IF(g.pure(KStr + ':Contains', SearchIn=spn20, Substring=kl19, bUseCase=False, bSearchFromEnd=False), lambda: (g.set('IsLarge', True), g.set('FlinchAmp', 0.45)))
        for kw19 in ('white_shark', 'white_var'):
            g.IF(g.pure(KStr + ':Contains', SearchIn=spn20, Substring=kw19, bUseCase=False, bSearchFromEnd=False), lambda: g.set('IsWhite', True))
        g.IF(g.pure(KStr + ':Contains', SearchIn=spn20, Substring='megalodon', bUseCase=False, bSearchFromEnd=False), lambda: g.set('FlinchAmp', 0.25))
        # R19 Deep-Water Great White Jaws Vertical Ambush level eligibility (also depth-traced dynamically >= 14m below diver!)
        g.set('JawsLvlOK', False)
        lv19_ = g.call(GS + ':GetCurrentLevelName', bRemovePrefixString=True)['ReturnValue']
        for jlv19 in ('L_CrackCanyon', 'L_Mystery', 'L_HawaiiWreck', 'L_CaribicWreck', 'L_FloridaPlatform', 'L_SunkenCity'):
            g.IF(g.pure(KStr + ':Contains', SearchIn=lv19_, Substring=jlv19, bUseCase=False, bSearchFromEnd=False), lambda: g.set('JawsLvlOK', True))
        g.set('RetTier71', 0.0)   # R18 + R30 NR71 per-species retreat gate: tiger + great white resist T1-2 spears; Megalodon (ALL maps!) retreats ONLY to T3 Bangstick headshot!
        for k71 in ('tiger', 'DA_S_white_shark', 'DA_S_white_var'):
            g.IF(g.pure(KStr + ':Contains', SearchIn=spn20, Substring=k71, bUseCase=False, bSearchFromEnd=False), lambda: g.set('RetTier71', 3.0))
        g.IF(g.pure(KStr + ':Contains', SearchIn=spn20, Substring='megalodon', bUseCase=False, bSearchFromEnd=False),
             lambda: g.set('RetTier71', 99.0))
        def small36():   # SPAWN36: larger stalk standoff + faster break-off for smaller species (great white untouched)
            g.IF(g.expr('s > 0.5', s=g.oget(g.get('GM'), 'SmallStalk36', GCP)),
                 lambda: (g.set('StalkRadK', 1.25), g.set('DisengageK', 0.55)))
        for k36 in ('blue', 'lemon', 'wtip', 'mako'):
            g.IF(g.pure(KStr + ':Contains', SearchIn=spn20, Substring=k36, bUseCase=False, bSearchFromEnd=False), small36)
        def scale36():   # SPAWN36: Cuba (CareerIdx 2) bull ~+30% (promote_all); CaribicWreck hammer +25%
            ci_ = g.oget(g.get('GM'), 'CareerIdx', GCP)
            def mul_(k):
                g.set('ScaleK', g.expr('ScaleK * k', k=k))
                g.call('/Script/Engine.Actor:SetActorScale3D', NewScale3D=g.vec(g.get('ScaleK'), g.get('ScaleK'), g.get('ScaleK')))
            g.IF(g.expr('c == 2', c=ci_),
                 lambda: g.IF(g.pure(KStr + ':Contains', SearchIn=spn20, Substring='bull', bUseCase=False, bSearchFromEnd=False), lambda: mul_(1.30)))
            g.IF(g.expr('c == 3', c=ci_),
                 lambda: g.IF(g.pure(KStr + ':Contains', SearchIn=spn20, Substring='hammer', bUseCase=False, bSearchFromEnd=False), lambda: mul_(1.25)))
        scale36()
        g.set('RiseK', 0.0)   # S26: rise-from-below ambush weight (x GM RiseP): white/mega always eligible, mako sometimes, tiger/bull rarely, others never
        for k26, r26 in (('mako', 0.6), ('mega', 1.0), ('tiger', 0.35), ('bull', 0.35), ('white', 1.0)):
            g.IF(g.pure(KStr + ':Contains', SearchIn=spn20, Substring=k26, bUseCase=False, bSearchFromEnd=False), lambda r26=r26: g.set('RiseK', r26))
        g.set('Grab29', False); g.set('GrabMeg', False); g.set('GrabOn', False)   # CAND75: apex grab-and-hold (Great White, Megalodon, Tiger, Bull, Hammerhead)
        for k29 in ('DA_S_white_shark', 'DA_S_white_var', 'DA_S_tiger_shark', 'DA_S_tiger_var', 'DA_S_bull_shark', 'DA_S_bull_var', 'DA_S_hammer_shark', 'DA_S_hammer_var'):
            g.IF(g.pure(KStr + ':Contains', SearchIn=spn20, Substring=k29, bUseCase=False, bSearchFromEnd=False), lambda: g.set('Grab29', True))
        g.IF(g.pure(KStr + ':Contains', SearchIn=spn20, Substring='DA_S_megalodon', bUseCase=False, bSearchFromEnd=False), lambda: (g.set('Grab29', True), g.set('GrabMeg', True)))
        g.set('MegAI', g.pure(KStr + ':Contains', SearchIn=spn20, Substring='DA_S_megalodon', bUseCase=False, bSearchFromEnd=False))   # MEG30
        g.set('BoneBend', g.pure(KStr + ':Contains', SearchIn=g.pure(KS + ':GetObjectName', Object=g.oget(sp, 'SkAnim', SDP)), Substring='BS20', bUseCase=False, bSearchFromEnd=False))   # STEP20 anim
        skm_ = g.oget(sp, 'SkMesh', SDP)
        def setmesh():
            g.call('/Script/Engine.SkeletalMeshComponent:SetSkeletalMeshAsset', self=g.get('Mesh'), NewMesh=skm_)
            g.FOR(0, g.expr('n - 1', n=g.pure('/Script/Engine.PrimitiveComponent:GetNumMaterials', self=g.get('Mesh'))), lambda i_: g.call('/Script/Engine.PrimitiveComponent:SetMaterial', self=g.get('Mesh'), ElementIndex=i_))   # qa11: species change resets the material (override -> none = the new mesh's own MI)
            g.call('/Script/Engine.MeshComponent:SetScalarParameterValueOnMaterials', self=g.get('Mesh'), ParameterName='Bend', ParameterValue=0.0)
            g.call('/Script/Engine.MeshComponent:SetScalarParameterValueOnMaterials', self=g.get('Mesh'), ParameterName='BendD', ParameterValue=0.0)
            g.call('/Script/Engine.SceneComponent:K2_SetRelativeLocationAndRotation', self=g.get('Mesh'), NewLocation=g.oget(sp, 'MeshOffset', SDP),
                   NewRotation=g.pure(KM + ':MakeRotator', Roll=0.0, Pitch=0.0, Yaw=g.oget(sp, 'MeshYaw', SDP)), bSweep=False, bTeleport=True)
            g.IF(g.pure(KS + ':IsValid', Object=g.oget(sp, 'SkAnim', SDP)), lambda: g.call('/Script/Engine.SkeletalMeshComponent:PlayAnimation', self=g.get('Mesh'), NewAnimToPlay=g.oget(sp, 'SkAnim', SDP), bLooping=True))
            bxe = g.oget(sp, 'BoxExtent', SDP)
            g.call('/Script/Engine.BoxComponent:SetBoxExtent', self=g.get('Body'), InBoxExtent=bxe, bUpdateOverlaps=True)
            g.set('HalfLen', g.brk(bxe)['X'])
        g.IF(g.pure(KS + ':IsValid', Object=skm_), setmesh)
    g.IF(g.pure(KS + ':IsValid', Object=sp), ini)
    g.set('Home', g.loc()); g.set('Goal', g.loc())
    # Decide: one attractor every 2..4 s, lowest slot with score > 0 wins (attack / stalk / patrol), flee overrides
    g = s_decide
    g.set('NextDecide', g.expr('Now + 2.0 + 2.0 * r', r=g.pure(KM + ':RandomFloat')))
    dv = g.get('DiverRef')
    def withdiver():
        g.set('Dist', g.vdist(g.loc(dv), g.loc()))
        gm = g.get('GM')
        fa = g.oget(gm, 'FleeAt', GCP); aa = g.oget(gm, 'AttackAt', GCP)
        dead = g.oget(dv, 'Dead', DCP)
        def pick():
            def stalk_or_patrol():
                g.IF(g.expr('(Now < fa) && ((Dist < 1500.0) || ((Behaviour == 2) && (Dist < 2700.0)))', fa=fa),
                     lambda: g.set('Behaviour', 2), lambda: g.set('Behaviour', 3))
            g.IF(g.expr('(Now >= aa) || ((Now >= fa) && (Dist < AttackDist))', aa=aa, fa=fa), lambda: (g.IF(g.expr('!LoggedAtk'), lambda: (g.set('LoggedAtk', True), g.call(KS + ':PrintString', InString=cat(g, '[attack] ', g.pure(KStr + ':Conv_DoubleToString', InDouble=g.expr('Now - (f - ft)', f=fa, ft=g.oget(gm, 'FleeTimeSec', GCP))), ' s after start, dist ', g.pure(KStr + ':Conv_DoubleToString', InDouble=g.get('Dist'))), bPrintToScreen=False, bPrintToLog=True))), g.set('Behaviour', 1), g.set('NextRetarget', 0.0)), stalk_or_patrol)
        # STEP20 state machine (replaces 'attack whenever the global attack clock allows'): Flee(4) -> Roam(8) -> Stalk(2) -> Approach(6) -> Strike(1) -> Retreat(7) -> Stalk
        def pick20():
            def stalk20():   # MEG30: Meg never stalks / circles
                g.IF(g.get('MegAI'), lambda: g.IF(g.expr('Behaviour != 9'), meghold30), stalk20o)
            def stalk20o():
                g.set('Behaviour', 2); g.set('StalkUntil', g.expr('Now + (5.0 + 7.0 * r) * StalkK', r=g.pure(KM + ':RandomFloat'))); g.set('NextRetarget', 0.0); g.set('InspT', g.pure(KM + ':SelectFloat', A=g.expr('Now + 1.5 + 2.5 * r', r=g.pure(KM + ':RandomFloat')), B=-100.0, bPickA=g.expr('r < 0.5 * q', r=g.pure(KM + ':RandomFloat'), q=g.oget(g.get('GM'), 'StalkV28', GCP))))   # S28 inspection pass
                g.IF(g.get('Desp'), lambda: g.set('StalkUntil', g.expr('Now + 1.0 + 1.5 * r', r=g.pure(KM + ':RandomFloat'))))   # AI29
            def appr20():
                g.set('Behaviour', 6); g.set('ApprPick', True); g.set('ApprT0', g.get('Now')); g.set('NextRetarget', 0.0)
                g.call(KS + ':PrintString', InString=cat(g, '[ai20] approach dist ', g.pure(KStr + ':Conv_DoubleToString', InDouble=g.get('Dist'))), bPrintToScreen=False, bPrintToLog=True)
            def hunt20():
                g.IF(g.expr('Behaviour == 2'), lambda: g.IF(g.expr('Now >= StalkUntil'), appr20),
                     lambda: g.IF(g.expr('(Behaviour != 1) && (Behaviour != 6) && !((Behaviour == 7) && (Now < AwayUntil))'), stalk20))
            def calm20():   # original pre-attack phase (unchanged): stalk when near, patrol otherwise   # MEG30: Meg holds in open water instead
                g.IF(g.get('MegAI'), lambda: g.IF(g.expr('(Now < fa) && ((Dist < 1500.0) || ((Behaviour == 9) && (Dist < 5000.0)))', fa=fa), lambda: g.IF(g.expr('Behaviour != 9'), meghold30), lambda: g.set('Behaviour', 3)),
                     lambda: g.IF(g.expr('(Now < fa) && ((Dist < 1500.0) || ((Behaviour == 2) && (Dist < 2700.0)))', fa=fa), lambda: g.set('Behaviour', 2), lambda: g.set('Behaviour', 3)))
            def open36():   # SPAWN36: ~30 s free-roam (patrol); cancel early if player very close
                ou_ = g.oget(gm, 'OpenRoamUntil', GCP); on_ = g.oget(gm, 'OpenRoam36', GCP); oc_ = g.oget(gm, 'OpenRoamCancelCm', GCP)
                g.IF(g.expr('(o > 0.5) && (Dist < c)', o=on_, c=oc_), lambda: g.oset(gm, 'OpenRoamUntil', 0.0, GCP))
                g.IF(g.expr('(o > 0.5) && (Now < u)', o=on_, u=ou_),
                     lambda: g.set('Behaviour', 3),
                     lambda: g.IF(g.expr('(Now >= aa) || ((Now >= fa) && (Dist < AttackDist))', aa=aa, fa=fa), hunt20, calm20))
            open36()   # SPAWN36
        g.IF(g.expr('(Behaviour == 4) || ((Behaviour == 8) && (Now < RoamUntil))'), lambda: g.set('NextDecide', g.expr('Now + 1.0')),
             lambda: g.IF(g.expr('!x', x=dead), pick20, lambda: g.set('Behaviour', 3)))
    g.IF(g.pure(KS + ':IsValid', Object=dv), withdiver, lambda: g.set('Behaviour', 3))
    # TakeHit (FUN_1000b730 / FUN_1000b800): HP += affect_direct * zone * diff ; DoT after delay
    def nr71(g):   # NR71 + R30: True = no retreat (flinch only). Bangsticks (idx 1..3) ALWAYS make non-Meg sharks retreat; T3 Bangstick (idx 3) makes Meg flinch & retreat ONLY on a headshot (Score >= 1.50)!
        gm_ = g.get('GM'); wt_ = g.oget(gm_, 'WTier71', GCP); wi_ = g.oget(gm_, 'WeaponIndex', GCP)
        t_ = g.pure(KM + ':SelectInt', A=g.pure(KA + ':Array_Get', TargetArray=wt_, Index=wi_)['Item'], B=3, bPickA=g.expr('(i >= 0) && (i < n)', i=wi_, n=g.pure(KA + ':Array_Length', TargetArray=wt_)))
        is_bs_ = g.expr('(i >= 1) && (i <= 3)', i=wi_)
        meg_bs3_hs_ = g.expr('MegAI && (i == 3) && (Score >= 1.50)', i=wi_)
        bs_nonmeg_ = g.expr('b && !MegAI', b=is_bs_)
        return g.expr('(o > 0.5) && !bnm && !mhs && (t < RetTier71)', o=g.oget(gm_, 'NoRetreat71', GCP), bnm=bs_nonmeg_, mhs=meg_bs3_hs_, t=t_)
    def meg_t1_shrug(g):   # R18 + R30: Megalodon shrugs Tier <= 1 weapon (knife / T1 spear / T1 bangstick) -> NO retreat AND NO flinch!
        gm_ = g.get('GM'); wt_ = g.oget(gm_, 'WTier71', GCP); wi_ = g.oget(gm_, 'WeaponIndex', GCP)
        t_ = g.pure(KM + ':SelectInt', A=g.pure(KA + ':Array_Get', TargetArray=wt_, Index=wi_)['Item'], B=3, bPickA=g.expr('(i >= 0) && (i < n)', i=wi_, n=g.pure(KA + ':Array_Length', TargetArray=wt_)))
        isk_ = g.expr('(r <= 0.0) && (l <= 0.0) && !z', r=g.entry('DRate'), l=g.entry('DLen'), z=g.entry('UseZones'))
        return g.expr('MegAI && (o > 0.5) && (k || (t <= 1))', o=g.oget(gm_, 'NoRetreat71', GCP), k=isk_, t=t_)
    g = s_hit
    def hit():
        dm = g.call(GCP + ':ToSharkMult', self=g.get('GM'), _exec=False)['M']
        lp = g.pure('/Script/Engine.KismetMathLibrary:InverseTransformLocation', T=g.pure('/Script/Engine.Actor:GetTransform'), Location=g.entry('HitLoc'))
        lb = g.brk(lp)
        g.set('Score', 1.0)  # temp: zone multiplier
        def zones():
            t = g.expr('(x / HalfLen + 1.0) * 0.5', x=lb['X'])
            # R30: Clean rewarding hit zones (tail 0.60, rear 0.80, mid-body 1.00, front/gills 1.10, headshot 1.55 across full head/snout t >= 0.78!)
            g.IF(g.expr('t < 0.25', t=t), lambda: g.set('Score', 0.60), lambda: g.IF(g.expr('t < 0.50', t=t), lambda: g.set('Score', 0.80),
                 lambda: g.IF(g.expr('t < 0.72', t=t), lambda: g.set('Score', 1.00),
                 lambda: g.IF(g.expr('t >= 0.78', t=t), lambda: g.set('Score', 1.55), lambda: g.set('Score', 1.10)))))
        g.IF(g.entry('UseZones'), zones)
        dmg = g.expr('d * Score * m', d=g.entry('Dir'), m=dm)
        g.set('HP', g.expr('HP - x', x=dmg))
        # R23 #163: Damage-scaled HitSeverity (0.15..1.0) & stressed retreat PanicAmt (0..1) — skipped when Meg shrugs Tier-1!
        hs23_ = g.pure(KM + ':FClamp', Value=g.expr('d / max(1.0, HPMax)', d=dmg), Min=0.15, Max=1.0)
        g.IF(g.expr('!nf', nf=meg_t1_shrug(g)), lambda: (
            g.set('Fear', g.expr('Fear + x', x=dmg)),
            g.set('HitT0', g.now()),
            g.set('HitSeverity', g.pure(KM + ':FMax', A=g.get('HitSeverity'), B=hs23_)),
            g.set('PanicAmt', g.pure(KM + ':FClamp', Value=g.pure(KM + ':FMax', A=g.get('PanicAmt'), B=g.expr('0.45 + 0.55 * h', h=hs23_)), Min=0.0, Max=1.0)),
        ))
        g.set('WoundBloodUntil75', g.expr('q_n + 4.0', q_n=g.now())); blood(g, g.entry('HitLoc'), 0.65)
        # STEP 18D: shot during the wind-up / charge (attack mode and within ~2 s of bite range) -> abort, flinch, flee 3-5 s, then normal decide
        dvf = g.get('DiverRef')
        def flinch():
            away = g.vsub(g.loc(), g.loc(dvf))
            g.set('FleeUntil', g.expr('Now + 3.0 + 2.0 * r', r=g.pure(KM + ':RandomFloat')))
            g.set('Behaviour', 4); g.set('AwayUntil', g.expr('Now + 10.0')); g.set('AwayGoal', g.vadd(g.loc(), g.vmul(away, 10.0)))
            g.set('BiteCD', g.expr('Now + 12.0')); g.set('NextDecide', g.expr('Now + 5.0')); g.set('CloseT', 0.0); g.set('NextRetarget', 0.0)
            g.set('FlinchT0', g.get('Now'))
            g.set('FlinchSgn', g.pure(KM + ':SignOfFloat', A=g.vdot(g.pure('/Script/Engine.Actor:GetActorRightVector'), away)))
            pass   # STEP20: 18D2 120 deg teleport snap removed (visible pop, part of the 'spin'); the 3x turn-rate window still swings it away
            g.set('YawVel', 0.0)
            g.set('BendS', g.expr('0.35 * s', s=g.get('FlinchSgn')))   # body snaps into a bend away from the diver; the existing FInterpTo relaxes it
            g.call(KS + ':PrintString', InString='[flinch] attack aborted', bPrintToScreen=False)
        def flinch71():   # NR71: shot during the charge / grab -> body flinch only (Behaviour kept, no flee); short bite cooldown so the flinch reads
            g.set('FlinchT0', g.get('Now'))
            g.IF(g.pure(KS + ':IsValid', Object=dvf), lambda: g.set('FlinchSgn', g.pure(KM + ':SignOfFloat', A=g.vdot(g.pure('/Script/Engine.Actor:GetActorRightVector'), g.vsub(g.loc(), g.loc(dvf))))))
            g.set('YawVel', 0.0); g.set('BendS', g.expr('0.35 * s', s=g.get('FlinchSgn')))
            g.set('BiteCD', g.pure(KM + ':FMax', A=g.get('BiteCD'), B=g.expr('Now + 1.5')))
            g.call(KS + ':PrintString', InString='[nr71] charge flinch (no retreat)', bPrintToScreen=False, bPrintToLog=True)
        def gbrk29():   # GRAB29 + R31: knife or weapon counterattack mid-grab ALWAYS releases diver immediately & peels shark away cleanly!
            g.set('GrabOn', False); g.oset(dvf, 'Grabbed', False, DCP); g.oset(g.get('GM'), 'LastBiteAt', g.get('Now'), GCP)
            def peel_brk31():
                aw31_ = g.vnorm(g.vsub(g.loc(), g.loc(dvf)))
                g.set('Behaviour', 7); g.set('AwayUntil', g.expr('Now + 6.5')); g.set('AwayGoal', g.vadd(g.loc(), g.vmul(aw31_, 3600.0)))
                g.set('BiteCD', g.pure(KM + ':FMax', A=g.get('BiteCD'), B=g.expr('Now + 6.5')))
                g.set('NextDecide', g.expr('Now + 6.0')); g.set('NextRetarget', 0.0)
            g.IF(meg_t1_shrug(g), lambda: (peel_brk31(), g.call(KS + ':PrintString', InString='[grab31] meg counterattack release & peel', bPrintToScreen=False, bPrintToLog=True)),
                 lambda: g.IF(nr71(g), lambda: (flinch71(), peel_brk31()), flinch))
            g.call(KS + ':PrintString', InString=cat(g, '[grab29] counterattack break hits ', g.pure(KStr + ':Conv_DoubleToString', InDouble=g.get('GrabHits'))), bPrintToScreen=False, bPrintToLog=True)
        g.IF(g.pure(KM + ':BooleanAND', A=g.get('GrabOn'), B=g.pure(KS + ':IsValid', Object=dvf)), gbrk29)
        def chk():
            d_ = g.vdist(g.loc(dvf), g.loc())
            g.IF(g.expr('(Behaviour == 1) && (d < HalfLen * ScaleK + 120.0 + 2.2 * Speed * max(SpdS, 1.0))', d=d_),
                 lambda: g.IF(meg_t1_shrug(g), lambda: g.call(KS + ':PrintString', InString='[meg_t1] shrug off charge hit (no flinch/retreat)', bPrintToScreen=False, bPrintToLog=True),
                              lambda: g.IF(nr71(g), flinch71, flinch)))
        g.IF(g.pure(KS + ':IsValid', Object=dvf), chk)
        def dot():
            st = g.expr('Now + d', d=g.entry('DDelay'))
            g.call(KA + ':Array_Add', TargetArray=g.get('DotStart'), NewItem=st)
            g.call(KA + ':Array_Add', TargetArray=g.get('DotEnd'), NewItem=g.expr('a + b', a=st, b=g.entry('DLen')))
            g.call(KA + ':Array_Add', TargetArray=g.get('DotRate'), NewItem=g.expr('r * m', r=g.entry('DRate'), m=dm))
        g.IF(g.expr('r > 0.0', r=g.entry('DRate')), dot)
        g.IF(g.expr('Fear >= 100.0'), lambda: g.IF(nr71(g), lambda: g.set('Fear', 0.0), lambda: (g.set('FleeUntil', g.expr('Now + 10.0')), g.set('Fear', 0.0), g.set('Behaviour', 4))))   # NR71: no panic flee when gated
        # STEP20: every damaging hit -> Wounded/Flee: hard turn away + tail-kick burst, curved escape to 25-40 m (out of sight in the murk), then Roam,
        # re-Stalk and a fresh surprise approach.  More hits = longer flee; low health (vs boldness) = flee far and long (FleeAll) before coming back.
        dvw = g.get('DiverRef')
        def wound20():
            g.set('HitN', g.expr('HitN + 1.0'))
            def meg_t1_keep():   # R18 Bug 00153: Megalodon completely shrugs off Tier 1 hits (damage/blood/HitN already applied; ZERO flinch, ZERO retreat, ZERO BiteCD!)
                g.call(KS + ':PrintString', InString=cat(g, '[meg_t1] shrug off hit (no flinch/retreat) hits ', g.pure(KStr + ':Conv_DoubleToString', InDouble=g.get('HitN')), ' hp ', g.pure(KStr + ':Conv_DoubleToString', InDouble=g.get('HP'))), bPrintToScreen=False, bPrintToLog=True)
            def wound_normal():
                g.set('FleeAll', g.expr('(HP / max(1.0, HPMax)) < (0.15 + 0.3 * (1.0 - Bold))'))
                g.set('Desp', g.expr('(q > 0.5) && (Bold >= 0.75) && ((HP / max(1.0, HPMax)) < 0.35)', q=g.oget(g.get('GM'), 'AiV29', GCP)))   # AI29 low-HP aggression (HOLD gate AiV29)
                g.IF(g.get('Desp'), lambda: g.set('FleeAll', False))
                g.set('Rnd', g.pure(KM + ':RandomFloat'))
                g.set('FleeSide', g.pure(KM + ':SelectFloat', A=1.0, B=-1.0, bPickA=g.expr('Rnd < 0.5')))
                g.set('FleeDistS', g.expr('(2500.0 + 1500.0 * r) * (1.0 + 0.4 * f)', r=g.pure(KM + ':RandomFloat'), f=b2f(g, g.get('FleeAll'))))
                g.set('FleeUntil', g.expr('Now + min(25.0, (3.0 + 3.0 * r) * FleeK * (1.0 + 0.4 * (HitN - 1.0)) * (1.0 + 1.5 * f))', r=g.pure(KM + ':RandomFloat'), f=b2f(g, g.get('FleeAll'))))
                g.IF(g.get('Desp'), lambda: (g.set('FleeUntil', g.expr('Now + 2.0 + 1.5 * r', r=g.pure(KM + ':RandomFloat'))), g.set('FleeDistS', 1200.0)))   # AI29
                g.set('FleeT0', g.get('Now')); g.set('FlinchT0', g.get('Now'))
                def sgn20():
                    g.set('FlinchSgn', g.pure(KM + ':SignOfFloat', A=g.vdot(g.pure('/Script/Engine.Actor:GetActorRightVector'), g.vsub(g.loc(), g.loc(dvw)))))
                g.IF(g.pure(KS + ':IsValid', Object=dvw), sgn20)
                def flee36():
                    g.set('Behaviour', 4); g.set('NextDecide', g.expr('FleeUntil + 1.0')); g.set('NextRetarget', 0.0); g.set('AwayUntil', 0.0); g.set('CloseT', 0.0); g.set('RoamUntil', 0.0)
                    g.set('PanicAmt', g.pure(KM + ':FClamp', Value=g.pure(KM + ':FMax', A=g.get('PanicAmt'), B=g.expr('0.78 + 0.22 * HitSeverity')), Min=0.0, Max=1.0))
                    g.set('BiteCD', g.pure(KM + ':FMax', A=g.get('BiteCD'), B=g.expr('Now + 10.0')))
                    g.IF(g.get('Desp'), lambda: g.set('BiteCD', g.expr('Now + 4.0')))   # AI29
                    g.call(KS + ':PrintString', InString=cat(g, '[ai20] wounded hits ', g.pure(KStr + ':Conv_DoubleToString', InDouble=g.get('HitN')), ' hp ', g.pure(KStr + ':Conv_DoubleToString', InDouble=g.get('HP')),
                           ' flee_s ', g.pure(KStr + ':Conv_DoubleToString', InDouble=g.expr('FleeUntil - Now')), ' dist ', g.pure(KStr + ':Conv_DoubleToString', InDouble=g.get('FleeDistS'))), bPrintToScreen=False, bPrintToLog=True)
                def shrug36():   # SPAWN36 KnifeNoFlee36: large species flinch only (HP/Fear already applied above)
                    g.set('FlinchT0', g.get('Now')); g.set('FleeUntil', 0.0)  # SPAWN36: keep HitN; damage already applied
                    g.set('BendS', g.expr('0.25 * s', s=g.get('FlinchSgn')))
                    g.call(KS + ':PrintString', InString='[spawn36] knife shrug (large) flinch only', bPrintToScreen=False, bPrintToLog=True)
                spn36 = g.pure(KS + ':GetObjectName', Object=g.get('Species'))
                lg36 = g.pure(KM + ':BooleanOR',
                    A=g.pure(KStr + ':Contains', SearchIn=spn36, Substring='bull', bUseCase=False, bSearchFromEnd=False),
                    B=g.pure(KM + ':BooleanOR',
                        A=g.pure(KStr + ':Contains', SearchIn=spn36, Substring='tiger', bUseCase=False, bSearchFromEnd=False),
                        B=g.pure(KM + ':BooleanOR',
                            A=g.pure(KStr + ':Contains', SearchIn=spn36, Substring='megalodon', bUseCase=False, bSearchFromEnd=False),
                            B=g.pure(KM + ':BooleanOR',
                                A=g.pure(KStr + ':Contains', SearchIn=spn36, Substring='white_shark', bUseCase=False, bSearchFromEnd=False),
                                B=g.pure(KStr + ':Contains', SearchIn=spn36, Substring='white_var', bUseCase=False, bSearchFromEnd=False)))))
                # knife signature from BP_FidKnife DoHit: DRate=0 DLen=0 UseZones=false (spears pass DotRate/Zones)
                def shrug71():   # NR71: flinch only (tiger/white/meg vs tier 2, Mystery Meg vs tier 2-3) - HP/Fear/HitN already applied above
                    g.set('FlinchT0', g.get('Now')); g.set('FleeUntil', 0.0); g.set('FleeAll', False)
                    g.set('BendS', g.expr('0.3 * s', s=g.get('FlinchSgn')))
                    g.call(KS + ':PrintString', InString=cat(g, '[nr71] flinch only (no retreat) gate ', g.pure(KStr + ':Conv_DoubleToString', InDouble=g.get('RetTier71')), ' hits ', g.pure(KStr + ':Conv_DoubleToString', InDouble=g.get('HitN')), ' hp ', g.pure(KStr + ':Conv_DoubleToString', InDouble=g.get('HP'))), bPrintToScreen=False, bPrintToLog=True)
                g.IF(g.expr('(d > 0.5) && (r <= 0.0) && (l <= 0.0) && !z && L', d=g.oget(g.get('GM'), 'KnifeNoFlee36', GCP), r=g.entry('DRate'), l=g.entry('DLen'), z=g.entry('UseZones'), L=lg36), shrug36, lambda: g.IF(nr71(g), shrug71, flee36))   # NR71
            g.IF(meg_t1_shrug(g), meg_t1_keep, wound_normal)
            g.oset(g.get('GM'), 'OpenRoamUntil', 0.0, GCP)   # SPAWN36: any damaging hit cancels opening roam
        g.IF(g.expr('(d > 0.0) && (HP > 0.0)', d=dmg), wound20)
        g.IF(g.expr('HP <= 0.0'), lambda: g.call(SCP + ':Die'))
    g.IF(g.expr('!Dead'), hit)
    # Die: trophy weight/length/score (FUN_10009aa0)
    g = s_die
    def die():
        g.set('Dead', True); g.set('Behaviour', 5); g.set('DeadTime', g.now()); g.set('DS41Settled', False)
        g.set('AnimEnable', 0.0); g.set('Sp54On', 0.0); g.set('AmbushState', 5); g.set('JawsAmbush', False); g.set('JawsCamFired', False); g.set('GrabOn', False)
        g.set('HeadSteerYaw', 0.0); g.set('HeadSteerPitch', 0.0); g.set('SwimThrust', 0.0); g.set('HitSeverity', 0.0); g.set('PanicAmt', 0.0)
        g.IF(g.pure(KS + ':IsValid', Object=g.get('DiverRef')), lambda: (g.oset(g.get('DiverRef'), 'JawsFocus', False, DCP), g.oset(g.get('DiverRef'), 'Grabbed', False, DCP)))
        g.set('DS41StartZ', g.brk(g.loc())['Z'])
        ds41_r0 = g.pure(KM + ':BreakRotator', InRot=g.pure('/Script/Engine.Actor:K2_GetActorRotation'))
        g.set('DS41Roll0', ds41_r0['Roll']); g.set('DS41Pitch0', ds41_r0['Pitch']); g.set('DS41Yaw0', ds41_r0['Yaw'])
        sp = g.get('Species')
        k = g.expr('(ScaleK - a) / max(0.0001, b - a)', a=g.oget(sp, 'ScaleMin', SDP), b=g.oget(sp, 'ScaleMax', SDP))
        wt = g.expr('a + (b - a) * k', a=g.oget(sp, 'WeightMinKg', SDP), b=g.oget(sp, 'WeightMaxKg', SDP), k=k)
        ln = g.expr('a + (b - a) * k', a=g.oget(sp, 'LengthMinM', SDP), b=g.oget(sp, 'LengthMaxM', SDP), k=k)
        sc = g.expr('s0 + (w - w0) / max(0.0001, w1 - w0) * (s1 - s0) + (r - 0.5) * 2.0', s0=g.oget(sp, 'ScoreMin', SDP), s1=g.oget(sp, 'ScoreMax', SDP),
                    w=wt, w0=g.oget(sp, 'WeightMinKg', SDP), w1=g.oget(sp, 'WeightMaxKg', SDP), r=g.pure(KM + ':RandomFloat'))
        g.set('Score', sc)
        KT = '/Script/Engine.KismetTextLibrary'
        ft = g.pure(KT + ':Conv_TextToString', InText=g.pure(KT + ':Conv_DoubleToText', Value=g.expr('l * 3.28084', l=ln), RoundingMode='HalfToEven', MinimumIntegralDigits=1, MaximumIntegralDigits=4, MinimumFractionalDigits=1, MaximumFractionalDigits=1))
        lb = g.pure(KT + ':Conv_TextToString', InText=g.pure(KT + ':Conv_DoubleToText', Value=g.expr('w * 2.20462', w=wt), RoundingMode='HalfToEven', MinimumIntegralDigits=1, MaximumIntegralDigits=5, MinimumFractionalDigits=1, MaximumFractionalDigits=1))
        txt = cat(g, g.oget(sp, 'Species', SDP), ' ', ft, ' ft long weighing ', lb, ' lb')
        g.set('KillText', txt)
        g.call('/Script/Engine.SkeletalMeshComponent:Stop', self=g.get('Mesh'))
        # DS8A white-only bounded procedural limp. Keep native actor collision/path unchanged.
        g.set('DS8LimpActive', g.pure(KStr + ':Contains', SearchIn=g.pure(KS + ':GetObjectName', Object=g.oget(sp, 'SkMesh', SDP)), Substring='SK_WhiteShark_Rig', bUseCase=False, bSearchFromEnd=False))
        g.IF(g.get('DS8LimpActive'), lambda: g.call('/Script/Engine.SkeletalMeshComponent:PlayAnimation', self=g.get('Mesh'), NewAnimToPlay=A('/Game/Shark/Core/Anim8A/DS20_LimpWhite').get_path_name(), bLooping=False))
        g.call(GCP + ':SharkKilled', self=g.get('GM'), KScore=g.get('Score'), KText=g.get('KillText'))
    g.IF(g.expr('!Dead'), die)
    # BeginPlay
    g = evg(Sbp); g.event('ReceiveBeginPlay')
    gmc = g.cast(g.pure(GS + ':GetGameMode'), GMc); g.set('GM', g.castout(gmc))
    dc = g.cast(g.pure(GS + ':GetPlayerPawn', PlayerIndex=0), Dc); g.set('DiverRef', g.castout(dc))
    g.set('Home', g.loc()); g.set('Goal', g.loc())
    g.set('StuckRefLoc35', g.loc()); g.set('StuckRefT35', g.now()); g.set('StuckCnt35', 0); g.set('StuckEscUntil35', -100.0)
    g.IF(g.pure(KS + ':IsValid', Object=g.get('Species')), lambda: g.call(SCP + ':InitSpecies'))
    # Tick
    g = evg(Sbp); ev = g.event('ReceiveTick')
    g.set('Dt', ev['DeltaSeconds']); g.set('Now', g.now())
    g.set('SpeedMul34', 1.0); g.set('Seen34', False); g.set('Straight34', False); g.set('MoveBlocked34', False)
    g.IF(g.expr('q > 0.5', q=g.oget(g.get('GM'), 'SpeedQA34', GCP)), lambda: g.set('Now', g.get('QAClock34')))
    def deadtick():
        g.set('AnimEnable', 0.0); g.set('Sp54On', 0.0); g.set('AmbushState', 5)
        # DEADSINK41: gated belly-up + traced seabed settle; DeadSink41<=0.5 = legacy open-air sink (bSweep=False)
        def legacy41():
            # body sinks 20 cm/s (shark_dead); NO belly-up roll in LIVE baseline despite comment
            g.IF(g.expr('Now - DeadTime < 30.0'), lambda: g.call('/Script/Engine.Actor:K2_AddActorWorldOffset', DeltaLocation=g.vec(0, 0, g.expr('0.0 - 20.0 * Dt')), bSweep=False, bTeleport=False))  # original DAT_1004fb80 = 20 cm/s
            g.set('Speed', g.expr('max(0.0, Speed - 30.0 * Dt)'))
            g.set('BendS', g.pure(KM + ':FInterpTo', Current=g.get('BendS'), Target=0.0, DeltaTime=g.get('Dt'), InterpSpeed=1.0)); bend28(g, b2f); g.call(MSP28, self=g.get('Mesh'), ParameterName='JawD', ParameterValue=0.0)   # qa7: body relaxes straight
            g.call('/Script/Engine.Actor:K2_AddActorWorldOffset', DeltaLocation=g.vmul(g.pure('/Script/Engine.Actor:GetActorForwardVector'), g.expr('Speed * Dt')), bSweep=False, bTeleport=False)
            g.call('/Script/Engine.SkeletalMeshComponent:SetPlayRate', self=g.get('Mesh'), Rate=g.expr('min(2.0, s / max(b, 1.0))', s=g.get('Speed'), b=g.oget(g.get('Species'), 'SpeedMinCmS', SDP)))
        def sink41():
            # R15: Preserve forward momentum on death! Shark glides & decelerates smoothly while rolling & sinking!
            g.set('Speed', g.expr('max(0.0, Speed - max(42.0, Speed * 0.55) * Dt)'))
            g.IF(g.expr('Speed > 1.0'), lambda: g.call('/Script/Engine.Actor:K2_AddActorWorldOffset', DeltaLocation=g.vmul(g.pure('/Script/Engine.Actor:GetActorForwardVector'), g.expr('Speed * Dt')), bSweep=True, bTeleport=False))
            g.set('BendS', g.pure(KM + ':FInterpTo', Current=g.get('BendS'), Target=0.0, DeltaTime=g.get('Dt'), InterpSpeed=1.5)); bend28(g, b2f); g.call(MSP28, self=g.get('Mesh'), ParameterName='JawD', ParameterValue=0.0)
            g.call('/Script/Engine.SkeletalMeshComponent:SetPlayRate', self=g.get('Mesh'), Rate=g.expr('min(0.65, Speed / 260.0)'))
            # roll belly-up (~180) over DeadRollSec
            ar_ = g.pure(KM + ':BreakRotator', InRot=g.pure('/Script/Engine.Actor:K2_GetActorRotation'))
            u_ = g.pure(KM + ':FClamp', Value=g.expr('(Now - DeadTime) / max(0.05, sec)', sec=g.oget(g.get('GM'), 'DeadRollSec', GCP)), Min=0.0, Max=1.0)
            eased41_ = g.expr('u * u * (3.0 - 2.0 * u)', u=u_)
            nr_ = g.pure(KM + ':RLerp', A=g.pure(KM + ':MakeRotator', Roll=g.get('DS41Roll0'), Pitch=g.get('DS41Pitch0'), Yaw=g.get('DS41Yaw0')), B=g.pure(KM + ':MakeRotator', Roll=180.0, Pitch=0.0, Yaw=g.get('DS41Yaw0')), Alpha=eased41_, bShortestPath=True)
            # Small nonperiodic wobble, zero at both endpoints; does not change sink/roll completion.
            nb8_ = g.pure(KM + ':BreakRotator', InRot=nr_)
            env8_ = g.expr('sin(3.141592653589793 * u) * sin(3.141592653589793 * u) * on', u=u_, on=b2f(g, g.get('DS8LimpActive')))
            age8_ = g.expr('Now - DeadTime')
            wob8_ = g.pure(KM + ':MakeRotator', Roll=g.expr('r + e * (2.2 * sin(t * 0.77) + 0.8 * sin(t * 1.41))', r=nb8_['Roll'], e=env8_, t=age8_), Pitch=g.expr('p + e * 0.65 * sin(t * 0.63)', p=nb8_['Pitch'], e=env8_, t=age8_), Yaw=g.expr('y + e * 0.75 * sin(t * 0.51)', y=nb8_['Yaw'], e=env8_, t=age8_))
            g.call('/Script/Engine.Actor:K2_SetActorRotation', NewRotation=wob8_, bTeleportPhysics=False)
            # Evaluate baked 20s damped-gravity bone offsets at the shared duration fraction.
            g.IF(g.get('DS8LimpActive'), lambda: g.call('/Script/Engine.SkeletalMeshComponent:SetPosition', self=g.get('Mesh'), InPos=g.expr('u * 20.0', u=u_), bFireNotifies=False))
            def ds41_move_only():
                # downward sphere trace for seabed (mesh has NO_COLLISION — must trace, not phys ragdoll)
                loc_ = g.loc(); lb_ = g.brk(loc_)
                tr_ = g.call(KS + ':SphereTraceSingle', Start=loc_, End=g.vec(lb_['X'], lb_['Y'], g.expr('z - 4000.0', z=lb_['Z'])), Radius=g.expr('max(40.0, HalfLen * ScaleK * 0.2)'), TraceChannel='TraceTypeQuery1', bTraceComplex=True, DrawDebugType='None', bIgnoreSelf=True)
                hb_ = g.pure(GS + ':BreakHitResult', Hit=tr_['OutHit'])
                hitz_ = g.brk(hb_['Location'])['Z']
                off_ = g.oget(g.get('GM'), 'DeadSettleOffCm', GCP)
                floor_ = g.expr('h + o', h=hitz_, o=off_)
                # desired sink + slight drift
                drift_ = g.oget(g.get('GM'), 'DeadDriftCmS', GCP)
                sink_ = g.oget(g.get('GM'), 'DeadSinkCmS', GCP)
                nx_ = g.expr('x + d * Dt * (r - 0.5)', x=lb_['X'], d=drift_, r=g.pure(KM + ':RandomFloat'))
                ny_ = g.expr('y + d * Dt * (r - 0.5)', y=lb_['Y'], d=drift_, r=g.pure(KM + ':RandomFloat'))
                # Timed eased sink shares DeadRollSec with the roll; speed remains fallback if no floor hit.
                timed_z41_ = g.expr('start + (floor - start) * alpha', start=g.get('DS41StartZ'), floor=floor_, alpha=eased41_)
                nz_ = g.pure(KM + ':SelectFloat', A=timed_z41_, B=g.expr('z - s * Dt', z=lb_['Z'], s=sink_), bPickA=tr_['ReturnValue'])
                def settle():
                    g.set('DS41Settled', True); g.set('DS41HitZ', hitz_)
                    g.call('/Script/Engine.Actor:K2_SetActorLocation', NewLocation=g.vec(lb_['X'], lb_['Y'], floor_), bSweep=False, bTeleport=False)
                def move():
                    g.call('/Script/Engine.Actor:K2_SetActorLocation', NewLocation=g.vec(nx_, ny_, nz_), bSweep=False, bTeleport=False)
                g.IF(g.expr('hit && ((Now - DeadTime) >= sec)', hit=tr_['ReturnValue'], sec=g.oget(g.get('GM'), 'DeadRollSec', GCP)), settle, move)
            g.IF(g.get('DS41Settled'), lambda: None, ds41_move_only)
        g.IF(g.expr('d > 0.5', d=g.oget(g.get('GM'), 'DeadSink41', GCP)), sink41, legacy41)
    def livetick():
        # damage over time list (+0xe18)
        def dotloop(i):
            ok = g.expr('(Now >= a) && (Now < b)', a=g.pure(KA + ':Array_Get', TargetArray=g.get('DotStart'), Index=i)['Item'],
                        b=g.pure(KA + ':Array_Get', TargetArray=g.get('DotEnd'), Index=i)['Item'])
            def ap():
                d = g.expr('r * Dt', r=g.pure(KA + ':Array_Get', TargetArray=g.get('DotRate'), Index=i)['Item'])
                g.set('HP', g.expr('HP - d', d=d)); g.set('Fear', g.expr('Fear + d', d=d))
            g.IF(ok, ap)
        g.FOR(0, g.expr('n - 1', n=g.pure(KA + ':Array_Length', TargetArray=g.get('DotStart'))), dotloop)
        g.IF(g.expr('Fear >= 100.0'), lambda: g.IF(nr71(g), lambda: g.set('Fear', 0.0), lambda: (g.set('FleeUntil', g.expr('Now + 10.0')), g.set('Fear', 0.0), g.set('Behaviour', 4))))   # NR71: no panic flee when gated
        g.IF(g.expr('HP <= 0.0'), lambda: g.call(SCP + ':Die'))
        g.IF(g.expr('Now >= NextDecide'), lambda: g.call(SCP + ':Decide'))
        dv = g.get('DiverRef')
        # STEP20: diver camera (view cone), Flee -> Roam, Approach -> Strike, Strike -> Retreat / back to Stalk, Retreat -> Stalk
        cm20 = g.pure(GS + ':GetPlayerCameraManager', PlayerIndex=0)
        g.set('CamLoc', g.pure('/Script/Engine.PlayerCameraManager:GetCameraLocation', self=cm20))
        g.set('CamFwd', g.pure(KM + ':GetForwardVector', InRot=g.pure('/Script/Engine.PlayerCameraManager:GetCameraRotation', self=cm20)))
        g.set('ViewDot', g.vdot(g.get('CamFwd'), g.vnorm(g.vsub(g.loc(), g.get('CamLoc')))))
        d20 = g.vdist(g.loc(dv), g.loc())
        def S20(x): return g.pure(KStr + ':Conv_DoubleToString', InDouble=x)
        def clip21(nm, dur, k=0.0):   # STR32: k = play-rate follows RateS (1.0..1.8)   # A21 one-shot (BS20 species only): the rig's own /Core/Anim20/<rig>/<nm>, back to SkAnim at OneShotEnd
            def go21():
                for rg21 in ['SK_BlueShark_Rig', 'SK_BullShark_Rig', 'SK_HammerShark_Rig', 'SK_LemonShark_Rig', 'SK_MakoShark_Rig', 'SK_MegaShark_Rig', 'SK_TigerShark_Rig', 'SK_WhiteShark_Rig', 'SK_WhitetipShark_Rig']:
                    g.IF(g.pure(KStr + ':Contains', SearchIn=g.pure(KS + ':GetObjectName', Object=g.oget(g.get('Species'), 'SkAnim', SDP)), Substring='BS20_' + rg21, bUseCase=False, bSearchFromEnd=False),
                         lambda rg21=rg21: g.call('/Script/Engine.SkeletalMeshComponent:PlayAnimation', self=g.get('Mesh'), NewAnimToPlay=A('/Game/Shark/Core/Anim20/%s/%s' % (rg21, nm)).get_path_name(), bLooping=False))
                g.set('OneShotEnd', g.expr('Now + %f' % dur)); g.set('OSk', k)
            g.IF(g.get('BoneBend'), go21)
        def fleedone20():
            g.set('Behaviour', 8); g.set('RoamUntil', g.expr('Now + (8.0 + 12.0 * r) * RoamK * (1.0 + 1.5 * f)', r=g.pure(KM + ':RandomFloat'), f=b2f(g, g.get('FleeAll'))))
            g.IF(g.get('Desp'), lambda: (g.set('RoamUntil', g.expr('Now + 1.5')), g.set('NextDecide', g.expr('Now + 1.5'))))   # AI29: no long roam when desperate
            g.set('Home', g.loc()); g.set('PatrolUntil', 0.0); g.set('NextRetarget', 0.0); g.set('NextDecide', g.get('RoamUntil'))
            g.call(KS + ':PrintString', InString=cat(g, '[ai20] flee done dist ', S20(d20), ' flee_t ', S20(g.expr('Now - FleeT0')), ' los ', g.pure(KStr + ':Conv_BoolToString', InBool=g.get('LosOK')), ' roam_s ', S20(g.expr('RoamUntil - Now'))), bPrintToScreen=False, bPrintToLog=True)
        g.IF(g.expr('(Behaviour == 4) && (((Now >= FleeUntil) && (d >= FleeDistS) && ((d > 2000.0) || !LosOK)) || (Now >= FleeUntil + 8.0))', d=d20), fleedone20)
        def stalkagain20():   # MEG30
            g.IF(g.get('MegAI'), meghold30, stalkagain20o)
        def stalkagain20o():
            g.set('Behaviour', 2); g.set('StalkUntil', g.expr('Now + (4.0 + 5.0 * r) * StalkK', r=g.pure(KM + ':RandomFloat'))); g.set('NextRetarget', 0.0); g.set('InspT', g.pure(KM + ':SelectFloat', A=g.expr('Now + 1.5 + 2.5 * r', r=g.pure(KM + ':RandomFloat')), B=-100.0, bPickA=g.expr('r < 0.5 * q', r=g.pure(KM + ':RandomFloat'), q=g.oget(g.get('GM'), 'StalkV28', GCP))))   # S28 inspection pass
            g.IF(g.get('Desp'), lambda: g.set('StalkUntil', g.expr('Now + 1.0 + 1.5 * r', r=g.pure(KM + ':RandomFloat'))))   # AI29
        def strike20():
            g.set('RiseOn', g.expr('ApprMode == 3'))   # S26
            g.set('JawsAmbush', g.expr('(ApprMode == 3) && IsWhite && JawsLvlOK'))   # R19 Jaws Poster Vertical Surface Ambush
            g.set('JawsCamFired', False)
            g.IF(g.get('JawsAmbush'), lambda: (g.oset(g.get('GM'), 'LastJawsAt19', g.get('Now'), GCP), g.call(KS + ':PrintString', InString=cat(g, '[jaws19] vertical surface ambush launched! d ', S20(d20)), bPrintToScreen=False, bPrintToLog=True)))
            g.set('Rnd', g.pure(KM + ':RandomFloat')); g.set('AtkVar', 0)   # S26 item 6: 1 rise-chomp, 2 camera chomp (stops ~2.2 m), 3 roll bite, 0 classic
            g.IF(g.expr('av > 0.5', av=g.oget(g.get('GM'), 'AtkVarOn', GCP)), lambda: g.IF(g.expr('ApprMode == 3'), lambda: g.set('AtkVar', 1), lambda: g.IF(g.expr('Rnd < 0.4'), lambda: g.set('AtkVar', 2), lambda: g.IF(g.expr('Rnd < 0.7'), lambda: g.set('AtkVar', 3)))))
            g.call(KS + ':PrintString', InString=cat(g, '[ai26] atkvar ', g.pure(KStr + ':Conv_IntToString', InInt=g.get('AtkVar'))), bPrintToScreen=False, bPrintToLog=True)
            g.set('Behaviour', 1); g.set('StrikeT0', g.get('Now')); g.set('MinD', 99999.0); g.set('NextRetarget', 0.0); g.set('AwayUntil', 0.0); g.set('CloseT', 0.0); g.set('CloseAtkT24', 0.0); g.set('AtkT0', g.get('Now'))
            # R39 (v1.0.9): ~22% dramatic fakeout pass ONLY when MissStreak39 == 0 (never back-to-back); after 1 fakeout or miss -> 100% committed head-on bite strike!
            g.set('Fakeout39', g.expr('(MissStreak39 == 0) && !JawsAmbush && !MegAI && (r < 0.22)', r=g.pure(KM + ':RandomFloat')))
            g.set('FakeSide39', g.pure(KM + ':SelectFloat', A=1.0, B=-1.0, bPickA=g.expr('r < 0.5', r=g.pure(KM + ':RandomFloat'))))
            clip21('A21_Charge', 0.733, 1.0)   # STR32: Charge speeds up with the strike   # pm28anim: wire the charge one-shot at strike start
            g.call(KS + ':PrintString', InString=cat(g, '[ai20] strike mode ', g.pure(KStr + ':Conv_IntToString', InInt=g.get('ApprMode')), ' fake39 ', g.pure(KStr + ':Conv_BoolToString', InBool=g.get('Fakeout39')), ' streak ', g.pure(KStr + ':Conv_IntToString', InInt=g.get('MissStreak39')), ' viewdot ', S20(g.get('ViewDot')), ' dist ', S20(d20), ' dz ', S20(g.expr('a - b', a=g.brk(g.loc())['Z'], b=g.brk(g.loc(dv))['Z']))), bPrintToScreen=False, bPrintToLog=True)
        def apprchk20():
            def arrived20():
                # R23 #07: shorten face-to-face standoff (30s -> 6.5s) so sharks never linger passively in front of the diver!
                g.IF(g.expr('(ViewDot < 0.34) || (((Now - ApprT0) > 6.5) && (Bold > 0.5)) || (d < 950.0)', d=d20), strike20,
                     lambda: g.IF(g.expr('(Now - ApprT0) > 12.0'), stalkagain20, lambda: (g.set('ApprSide', g.expr('0.0 - ApprSide')), g.IF(g.expr('ApprMode == 2'), lambda: g.set('ApprMode', 0)), g.set('NextRetarget', 0.0))))
            def amb29():   # AI29 cover ambush hold (HOLD gate AiV29)
                g.IF(g.expr('AmbHold < 1.0'), lambda: (g.set('AmbHold', g.expr('Now + 5.0 + 5.0 * r', r=g.pure(KM + ':RandomFloat'))), g.call(KS + ':PrintString', InString=cat(g, '[ai29] ambush hold d ', S20(d20)), bPrintToScreen=False, bPrintToLog=True)))
                g.IF(g.expr('(AmbHold > 1.0) && (ViewDot < 0.34) && (d < 2200.0)', d=d20), lambda: (g.set('AmbHold', 0.0), strike20()),
                     lambda: g.IF(g.expr('(AmbHold > 1.0) && (Now >= AmbHold)'), lambda: (g.set('AmbHold', 0.0), g.IF(g.expr('ViewDot < 0.6'), strike20, stalkagain20))))
            def arr29():
                g.IF(g.expr('(q > 0.5) && (ApprMode == 2)', q=g.oget(g.get('GM'), 'AiV29', GCP)), amb29, arrived20)
            dz26_ = g.expr('b - a', a=g.brk(g.loc())['Z'], b=g.brk(g.loc(dv))['Z'])
            hd26_ = g.pure(KM + ':Sqrt', A=g.expr('(ax - bx) * (ax - bx) + (ay - by) * (ay - by)', ax=g.brk(g.loc())['X'], ay=g.brk(g.loc())['Y'], bx=g.brk(g.loc(dv))['X'], by=g.brk(g.loc(dv))['Y']))
            def arrived26():   # S26 + R19 Jaws vertical ambush staging: brief hold deep beneath surface diver -> near-vertical strike
                g.IF(g.expr('RiseHold < 1.0'), lambda: (g.set('RiseHold', g.expr('Now + 1.5 + 1.5 * r + 1.5 * (1.0 - w)', r=g.pure(KM + ':RandomFloat'), w=b2f(g, g.get('IsWhite')))),
                     g.call(KS + ':PrintString', InString=cat(g, '[ai26] rise hold dz ', S20(dz26_), ' hd ', S20(hd26_)), bPrintToScreen=False, bPrintToLog=True)))
                g.IF(g.expr('(RiseHold > 1.0) && (Now >= RiseHold) && ((hd < 780.0) || ((Now - RiseHold) > 5.0)) && ((ViewDot < 0.65) || ((Now - RiseHold) > 6.5))', hd=hd26_), strike20)
            g.IF(g.expr('ApprMode == 3'), lambda: g.IF(g.expr('((dz > 900.0) && (hd < 1150.0)) || ((Now - ApprT0) > 28.0)', dz=dz26_, hd=hd26_), arrived26),
                 lambda: g.IF(g.expr('(a < 400.0) || ((Now - ApprT0) > 22.0)', a=g.vdist(g.loc(), g.get('ApprGoal'))), arr29))
        g.IF(g.expr('Behaviour == 6'), apprchk20)
        def strikechk20():
            g.set('MinD', g.pure(KM + ':FMin', A=g.get('MinD'), B=d20))
            # R24 Ballistic Attack Overshoot & Pull-Out (ZERO point-blank spinning!):
            # Track continuous close-range (< 700 cm) attack time without bite contact; the moment the shark passes/overshoots
            # or the diver sidesteps outside the frontal bite cone, immediately pull out straight+banking past for 3.2..4.5s!
            g.set('CloseAtkT24', g.expr('(CloseAtkT24 + Dt) * w', w=b2f(g, g.expr('!GrabOn && (d < 700.0)', d=d20))))
            fw24_ = g.pure('/Script/Engine.Actor:GetActorForwardVector')
            rt24_ = g.pure('/Script/Engine.Actor:GetActorRightVector')
            fd24_ = g.vdot(fw24_, g.vnorm(g.vsub(g.loc(dv), g.loc())))
            def overshoot24():
                fb24 = g.brk(fw24_); rb24 = g.brk(rt24_)
                bsg24_ = g.pure(KM + ':SelectFloat', A=1.0, B=-1.0, bPickA=g.expr('YawVel >= 0.0'))
                g.set('MissStreak39', g.expr('MissStreak39 + 1')); g.set('Fakeout39', False)
                g.set('Behaviour', 7); g.set('AwayUntil', g.expr('Now + 3.2 + 1.3 * r', r=g.pure(KM + ':RandomFloat'))); g.set('NextRetarget', 0.0); g.set('CloseAtkT24', 0.0)
                ag24_ = g.vadd(g.loc(), g.vec(g.expr('(fx * 0.90 + rx * 0.43 * s) * 2400.0', fx=fb24['X'], rx=rb24['X'], s=bsg24_), g.expr('(fy * 0.90 + ry * 0.43 * s) * 2400.0', fy=fb24['Y'], ry=rb24['Y'], s=bsg24_), -90.0))
                g.set('AwayGoal', ag24_)
                g.call(KS + ':PrintString', InString=cat(g, '[r24] ballistic overshoot pull-out d ', S20(d20), ' fdot ', S20(fd24_), ' cat ', S20(g.get('CloseAtkT24')), ' streak ', g.pure(KStr + ':Conv_IntToString', InInt=g.get('MissStreak39'))), bPrintToScreen=False, bPrintToLog=True)
                g.IF(g.get('MegAI'), megpeel30)
            def retreat20():
                fb20 = g.brk(g.pure('/Script/Engine.Actor:GetActorForwardVector'))
                g.set('MissStreak39', g.expr('MissStreak39 + 1')); g.set('Fakeout39', False)
                g.set('Behaviour', 7); g.set('AwayUntil', g.expr('Now + (3.6 + 1.4 * r) * RoamK', r=g.pure(KM + ':RandomFloat'))); g.set('NextRetarget', 0.0); g.set('CloseAtkT24', 0.0)
                g.set('AwayGoal', g.vadd(g.loc(), g.vec(g.expr('x * 2600.0', x=fb20['X']), g.expr('y * 2600.0', y=fb20['Y']), 0.0)))
                g.call(KS + ':PrintString', InString=cat(g, '[ai20] retreat pass mind ', S20(g.get('MinD')), ' streak ', g.pure(KStr + ':Conv_IntToString', InInt=g.get('MissStreak39'))), bPrintToScreen=False, bPrintToLog=True)
                g.IF(g.get('MegAI'), megpeel30)   # MEG30
            # R39: Fakeout pulls out cleanly abeam; committed head-on strikes only abort if genuinely passed behind diver (f < -0.15) or prolonged circling without facing!
            ovr_fk39_ = g.expr('Fakeout39 && (((d < 540.0) && (f < 0.28)) || ((MinD < 380.0) && (d > MinD + 140.0)))', d=d20, f=fd24_)
            ovr_cm39_ = g.expr('!Fakeout39 && (((d < 550.0) && (f < (0.0 - 0.15))) || ((CloseAtkT24 > 2.6) && (f < 0.55)))', d=d20, f=fd24_)
            ovr_cond24_ = g.expr('!GrabOn && !JawsAmbush && (a || b)', a=ovr_fk39_, b=ovr_cm39_)
            g.IF(g.expr('(Now < BiteCD) || ((Now - lb) < 5.5)', lb=g.oget(g.get('GM'), 'LastBiteAt', GCP)), lambda: g.IF(g.get('MegAI'), megpeel30, stalkagain20),
                 lambda: g.IF(ovr_cond24_, overshoot24, lambda: g.IF(g.expr('!GrabOn && (((Now - StrikeT0) > 14.0) || ((MinD < HalfLen * ScaleK + 250.0) && (d > MinD + 350.0)))', d=d20), retreat20)))
        g.IF(g.expr('(Behaviour == 1) && (Now >= AwayUntil)'), strikechk20, lambda: g.set('CloseAtkT24', 0.0))
        g.IF(g.expr('MegAI && (Behaviour == 1) && (Now >= AwayUntil) && !GrabOn && ((Now - StrikeT0) > 2.0) && (MinD < 1500.0) && (d > MinD + 250.0)', d=d20), lambda: (g.set('MissStreak39', g.expr('MissStreak39 + 1')), megpeel30()))   # MEG30: missed -> peel, no turn-back circle
        g.IF(g.expr('(Behaviour == 7) && (Now >= AwayUntil)'), stalkagain20)
        def megstrike30():   # MEG30: quick straight strike out of the open-water hold
            g.set('ApprMode', 0); g.set('AmbHold', 0.0); g.set('RiseHold', 0.0)
            strike20()
            g.set('AtkVar', 0); g.set('RiseOn', False); g.set('ApprSide', 1.0); g.set('Fakeout39', False)
            g.call(KS + ':PrintString', InString=cat(g, '[meg30] strike d ', S20(d20), ' viewdot ', S20(g.get('ViewDot')), ' hold_over ', S20(g.expr('Now - MegHoldT'))), bPrintToScreen=False, bPrintToLog=True)
        g.IF(g.expr('MegAI && (Behaviour == 9) && (Now >= oru) && (Now >= MegHoldT) && ((ViewDot < 0.3) || (Now >= MegHoldT + 4.0)) && (LosOK || (Now >= MegHoldT + 10.0)) && (Now >= BiteCD) && ((Now - lb) >= 12.0) && ((Now >= aa) || ((Now >= fa) && (d < AttackDist))) && !x',
                     oru=g.oget(g.get('GM'), 'OpenRoamUntil', GCP), lb=g.oget(g.get('GM'), 'LastBiteAt', GCP), aa=g.oget(g.get('GM'), 'AttackAt', GCP), fa=g.oget(g.get('GM'), 'FleeAt', GCP), d=d20, x=g.oget(dv, 'Dead', DCP)), megstrike30)
        def misschk32():   # MISS32: stamped by miss32 nearest-pick -> commit straight charge (roll already done on spear)
            g.set('MissSeen', g.get('MissAt')); gm32 = g.get('GM')
            el32_ = g.expr('(Behaviour != 1) && (Behaviour != 5) && !GrabOn && !x && (Now >= BiteCD)', x=g.oget(dv, 'Dead', DCP))
            def chg32():
                g.set('MissT32', g.get('Now')); g.oset(gm32, 'MissChgAt', g.get('Now'), GCP)
                g.set('ApprMode', 0); g.set('AmbHold', 0.0); g.set('RiseHold', 0.0)
                strike20()
                g.set('AtkVar', 0); g.set('RiseOn', False); g.set('ApprSide', 1.0); g.set('Fakeout39', False)
                g.call(KS + ':PrintString', InString=cat(g, '[miss32] charge d ', S20(d20), ' viewdot ', S20(g.get('ViewDot'))), bPrintToScreen=False, bPrintToLog=True)
            g.IF(el32_, chg32,
                 lambda: g.call(KS + ':PrintString', InString=cat(g, '[miss32] stamp stale beh ', g.pure(KStr + ':Conv_IntToString', InInt=g.get('Behaviour'))), bPrintToScreen=False, bPrintToLog=True))
        g.IF(g.expr('MissAt > MissSeen'), misschk32)
        # R19: Opportunistic Deep-Water Great White "Jaws Poster" Vertical Surface Ambush (probabilistic, cooldown-gated!)
        def jaws_opp19():
            g.set('JawsCheckT', g.expr('Now + 3.0'))
            dl19_ = g.brk(g.loc(dv)); sl19_ = g.brk(g.loc())
            wz19_ = g.oget(g.get('GM'), 'WaterSurfaceZ', GCP)
            dz19_ = g.expr('a - b', a=dl19_['Z'], b=sl19_['Z'])
            hd19_ = g.pure(KM + ':Sqrt', A=g.expr('(ax - bx) * (ax - bx) + (ay - by) * (ay - by)', ax=sl19_['X'], ay=sl19_['Y'], bx=dl19_['X'], by=dl19_['Y']))
            surf19_ = g.expr('ab || (ez > (w - 380.0))', ab=g.oget(dv, 'CamAbove', DCP), ez=g.oget(dv, 'EyeZ', DCP), w=wz19_)
            def try_jaws19():
                trJ19 = g.call(KS + ':LineTraceSingle', Start=g.loc(dv), End=g.vsub(g.loc(dv), g.vec(0.0, 0.0, 4500.0)), TraceChannel='TraceTypeQuery1', bTraceComplex=True, DrawDebugType='None', bIgnoreSelf=True)
                fz19_ = g.pure(KM + ':SelectFloat', A=g.brk(g.pure(GS + ':BreakHitResult', Hit=trJ19['OutHit'])['Location'])['Z'], B=g.expr('w - 4500.0', w=wz19_), bPickA=trJ19['ReturnValue'])
                def roll_jaws19():
                    def launch_jaws19():
                        g.set('ApprMode', 3); g.set('AmbHold', 0.0); g.set('RiseHold', 0.0)
                        strike20()
                    g.IF(g.expr('r < (jp * 0.65)', r=g.pure(KM + ':RandomFloat'), jp=g.oget(g.get('GM'), 'JawsProb19', GCP)), launch_jaws19, lambda: g.set('JawsCheckT', g.expr('Now + 10.0')))
                g.IF(g.expr('fz < (w - 1400.0)', fz=fz19_, w=wz19_), roll_jaws19)
            g.IF(g.expr('sf && (dz >= 850.0) && (hd <= 1450.0)', sf=surf19_, dz=dz19_, hd=hd19_), try_jaws19)
        g.IF(g.expr('IsWhite && JawsLvlOK && !GrabOn && !JawsAmbush && (Now >= oru) && (Now >= JawsCheckT) && ((Behaviour == 2) || (Behaviour == 3) || (Behaviour == 6)) && !pd && (Now >= BiteCD) && ((Now - lj) >= jcd) && ((Now >= aa) || ((Now >= fa) && (d < 2600.0))) && LosOK',
                    oru=g.oget(g.get('GM'), 'OpenRoamUntil', GCP), pd=g.oget(dv, 'Dead', DCP), lj=g.oget(g.get('GM'), 'LastJawsAt19', GCP), jcd=g.oget(g.get('GM'), 'JawsCD19', GCP), aa=g.oget(g.get('GM'), 'AttackAt', GCP), fa=g.oget(g.get('GM'), 'FleeAt', GCP), d=d20), jaws_opp19)
        def jaws_exit19():
            g.set('JawsAmbush', False); g.set('JawsCamFired', False)
            g.IF(g.pure(KM + ':BooleanAND', A=g.pure(KM + ':Not_PreBool', A=g.get('GrabOn')), B=g.pure(KS + ':IsValid', Object=dv)), lambda: g.oset(dv, 'JawsFocus', False, DCP))
        g.IF(g.expr('JawsAmbush && ((Behaviour != 1) || (Now < AwayUntil) || ((Now - StrikeT0) > 7.5))'), jaws_exit19)
        # R23 #07 + #160 Close-Range Commitment: NEVER loiter inside harpoon range (< 13.5 m)! Either launch a fast committed lunge OR bank swiftly back out into the gloom!
        def close_commit23():
            def bank_away23():
                aw23_ = g.brk(g.vnorm(g.vsub(g.loc(), g.loc(dv))))
                sg23_ = g.pure(KM + ':SelectFloat', A=1.0, B=-1.0, bPickA=g.expr('StalkDir >= 0.0'))
                g.set('Behaviour', 7); g.set('AwayUntil', g.expr('Now + 6.0')); g.set('NextRetarget', 0.0)
                g.set('AwayGoal', g.vadd(g.loc(), g.vec(g.expr('(x * 0.65 - y * 0.76 * s) * 2500.0', x=aw23_['X'], y=aw23_['Y'], s=sg23_), g.expr('(x * 0.76 * s + y * 0.65) * 2500.0', x=aw23_['X'], y=aw23_['Y'], s=sg23_), -140.0)))
            g.IF(g.expr('(Now >= BiteCD) && ((Now - lb) >= 8.0) && LosOK', lb=g.oget(g.get('GM'), 'LastBiteAt', GCP)), strike20, bank_away23)
        g.IF(g.expr('((Behaviour == 2) || (Behaviour == 3) || (Behaviour == 6)) && !Dead && !GrabOn && !pd && (Now >= oru) && (Now >= fa) && (d < 1350.0)',
                    pd=g.oget(dv, 'Dead', DCP), oru=g.oget(g.get('GM'), 'OpenRoamUntil', GCP), fa=g.oget(g.get('GM'), 'FleeAt', GCP), d=d20), close_commit23)
        def retarget():
            def att():
                fr26_ = g.brk(g.pure('/Script/Engine.Actor:GetActorForwardVector'))
                t30_ = g.brk(g.vsub(g.loc(dv), g.loc())); l30_ = g.expr('sqrt(x * x + y * y + 0.0001)', x=t30_['X'], y=t30_['Y'])
                sg30_ = g.pure(KM + ':SelectFloat', A=1.0, B=-1.0, bPickA=g.expr('(0.0 - ty * fx + tx * fy) >= 0.0', tx=t30_['X'], ty=t30_['Y'], fx=fr26_['X'], fy=fr26_['Y']))
                # R39 (v1.0.9): Committed head-on strikes aim straight at diver chest (ZERO lateral offset <= 1000 cm; tiny <= 150 cm organic curve > 1000 cm);
                # intentional Fakeout39 passes aim cleanly past the diver's flank!
                of_cm39_ = g.expr('s * min(0.45 * HalfLen * ScaleK, 150.0) * max(0.0, min(1.0, (l - 1000.0) / 900.0)) * b / l', s=sg30_, l=l30_, b=b2f(g, g.expr('(Behaviour == 1) && !MegAI && !JawsAmbush')))
                cm_pt39_ = g.vadd(g.loc(dv), g.vec(g.expr('0.0 - ty * o', ty=t30_['Y'], o=of_cm39_), g.expr('tx * o', tx=t30_['X'], o=of_cm39_), 0.0))
                of_fk39_ = g.expr('FakeSide39 * max(165.0, 0.72 * HalfLen * ScaleK) / l', l=l30_)
                fk_pt39_ = g.vadd(g.loc(dv), g.vec(g.expr('0.0 - ty * o + tx * 220.0 / l', tx=t30_['X'], ty=t30_['Y'], o=of_fk39_, l=l30_), g.expr('tx * o + ty * 220.0 / l', tx=t30_['X'], ty=t30_['Y'], o=of_fk39_, l=l30_), 0.0))
                side30_ = g.pure(KM + ':SelectVector', A=fk_pt39_, B=cm_pt39_, bPickA=g.get('Fakeout39'))
                jaws_pt19_ = g.vadd(g.loc(dv), g.vec(0.0, 0.0, -20.0))   # R19 Jaws vertical surge: straight up underneath diver torso/waterline!
                rise_pt19_ = g.pure(KM + ':SelectVector', A=jaws_pt19_, B=g.vadd(g.loc(dv), g.vec(g.expr('x * 120.0', x=fr26_['X']), g.expr('y * 120.0', y=fr26_['Y']), 0.0)), bPickA=g.get('JawsAmbush'))
                g.IF(g.expr('Now < AwayUntil'), lambda: g.set('Goal', g.get('AwayGoal')), lambda: g.set('Goal', g.pure(KM + ':SelectVector', A=rise_pt19_, B=side30_, bPickA=g.get('RiseOn'))))   # original substate 2: after a pass/bite swim 100 m past the target for 15 s, then re-approach
                g.set('NextRetarget', g.expr('Now + dt_rt', dt_rt=g.pure(KM + ':SelectFloat', A=0.08, B=0.50, bPickA=g.expr('(Behaviour == 1) && (Now >= AwayUntil) && !Fakeout39'))))
            def stalk():
                # A21 t71u surprise side lunge: low random chance while circling / inspecting close -> existing strike path (classic), tight turn, UTurn one-shot
                f21_ = g.brk(g.pure('/Script/Engine.Actor:GetActorForwardVector')); t21_ = g.brk(g.vsub(g.loc(dv), g.loc()))
                def lunge21():
                    g.set('LungeT0', g.get('Now'))
                    g.set('LungeSgn', g.pure(KM + ':SelectFloat', A=1.0, B=-1.0, bPickA=g.expr('(fx * ty - fy * tx) >= 0.0', fx=f21_['X'], fy=f21_['Y'], tx=t21_['X'], ty=t21_['Y'])))
                    strike20()
                    g.set('AtkVar', 0); g.set('RiseOn', False); g.set('ApprSide', g.get('LungeSgn'))
                    g.IF(g.expr('LungeSgn > 0.0'), lambda: clip21('A21_UTurn_R', 1.2), lambda: clip21('A21_UTurn_L', 1.2))   # pm28anim: 0.9 -> 1.2 s
                    g.call(KS + ':PrintString', InString=cat(g, '[a21] side lunge sgn ', g.pure(KStr + ':Conv_DoubleToString', InDouble=g.get('LungeSgn')), ' d ', g.pure(KStr + ':Conv_DoubleToString', InDouble=g.vdist(g.loc(dv), g.loc()))), bPrintToScreen=False, bPrintToLog=True)
                g.IF(g.expr('(av > 0.5) && (d < max(900.0, 2.6 * HalfLen * ScaleK)) && (r < 0.025) && (Now >= BiteCD) && ((Now - lb) >= 12.0) && ((Now - LungeT0) > 25.0) && LosOK && !x', av=g.oget(g.get('GM'), 'AtkVarOn', GCP), d=g.vdist(g.loc(dv), g.loc()), r=g.pure(KM + ':RandomFloat'), lb=g.oget(g.get('GM'), 'LastBiteAt', GCP), x=g.oget(dv, 'Dead', DCP)), lunge21)
                # circle the diver (CURIO31: max(20 m, 4.8 HL) +/-20%, was max(14 m, 3.4 HL)) (approach/stalk re-target every 1.0 + 0.3*rand s)
                # radial (diver -> shark, flattened) rotated 40 deg about Z, at the 1000 cm stalk radius (RotateAngleAxis came back zero)
                # qa7: radial flattened to the horizontal plane (+ small forward bias so a diver straight above/below never collapses the goal onto the diver -> spinning)
                d3_ = g.brk(g.vsub(g.loc(), g.loc(dv))); f3_ = g.brk(g.pure('/Script/Engine.Actor:GetActorForwardVector'))
                q28_ = g.oget(g.get('GM'), 'StalkV28', GCP)
                rb_ = g.brk(g.vnorm(g.vec(g.expr('x + f * 40.0', x=d3_['X'], f=f3_['X']), g.expr('y + f * 40.0', y=d3_['Y'], f=f3_['Y']), 0.0)))
                # R18: keep coherent orbit direction (tangent dot forward) instead of whipping left/right whenever the player pans their camera across the shark!
                g.set('StalkDir', g.pure(KM + ':SelectFloat', A=1.0, B=-1.0, bPickA=g.expr('(0.0 - ry * fx + rx * fy) >= 0.0', rx=rb_['X'], ry=rb_['Y'], fx=f3_['X'], fy=f3_['Y'])))
                sd20_ = g.get('StalkDir')
                # R23 #07 + #160: wide ominous stalking orbit at the outer edge of visibility (~1950..2600 cm — never an easy free harpoon shot!)
                off = g.vec(g.expr('(x * 0.766 - y * 0.643 * s) * max(2250.0 * StalkRadK, 5.2 * HalfLen * ScaleK) * (1.0 + 0.14 * sin(Now * 0.13 + HalfLen))', x=rb_['X'], y=rb_['Y'], s=sd20_), g.expr('(x * 0.643 * s + y * 0.766) * max(2250.0 * StalkRadK, 5.2 * HalfLen * ScaleK) * (1.0 + 0.14 * sin(Now * 0.13 + HalfLen))', x=rb_['X'], y=rb_['Y'], s=sd20_), g.pure(KM + ':FClamp', Value=g.expr('z + q * 180.0 * sin(Now * 0.19 + HalfLen * 1.3)', z=d3_['Z'], q=q28_), Min=g.expr('0.0 - 280.0 - 140.0 * q', q=q28_), Max=150.0))
                # S28 inspection pass (R23 #160: brisk outer-gloom silhouette pass >= 16.5 m, NEVER slow loitering inside harpoon range!)
                fw28_ = g.brk(g.pure('/Script/Engine.Actor:GetActorForwardVector')); fl28_ = g.pure(KM + ':Sqrt', A=g.expr('x*x + y*y + 0.0001', x=fw28_['X'], y=fw28_['Y']))
                nx28_ = g.expr('y / l', y=fw28_['Y'], l=fl28_); ny28_ = g.expr('0.0 - x / l', x=fw28_['X'], l=fl28_)
                sg28_ = g.pure(KM + ':SelectFloat', A=1.0, B=-1.0, bPickA=g.expr('(x * nx + y * ny) >= 0.0', x=d3_['X'], y=d3_['Y'], nx=nx28_, ny=ny28_))
                lp28_ = g.expr('max(1650.0, 4.2 * HalfLen * ScaleK)')
                po28_ = g.vec(g.expr('nx * s * L + (x / l) * 1100.0', nx=nx28_, s=sg28_, L=lp28_, x=fw28_['X'], l=fl28_), g.expr('ny * s * L + (y / l) * 1100.0', ny=ny28_, s=sg28_, L=lp28_, y=fw28_['Y'], l=fl28_), g.pure(KM + ':FClamp', Value=d3_['Z'], Min=-150.0, Max=60.0))
                ip28_ = g.expr('(Now >= InspT) && (Now < InspT + 6.0) && (Now < StalkUntil - 1.0)')
                g.IF(ip28_, lambda: (g.set('Goal', g.vadd(g.loc(dv), po28_)), g.set('NextRetarget', g.expr('Now + 0.35')),
                                     g.IF(g.expr('(d < L + HalfLen * ScaleK + 150.0) && (InspT > Now - 10.4)', L=lp28_, d=g.vdist(g.loc(dv), g.loc())), lambda: (g.set('InspT', g.expr('Now - 10.5')), g.call(KS + ':PrintString', InString=cat(g, '[insp28] pass dist ', g.pure(KStr + ':Conv_DoubleToString', InDouble=g.vdist(g.loc(dv), g.loc()))), bPrintToScreen=False, bPrintToLog=True)))),
                     lambda: (g.set('Goal', g.vadd(g.loc(dv), off)), g.set('NextRetarget', g.expr('Now + 1.0 + 0.3 * r', r=g.pure(KM + ':RandomFloat')))))
                # S28d seabed clearance (bug fix): stalk/inspection goals are diver-relative, so near the seabed (shallow starts, canyons) the goal sat at or under the ground and the body dragged through it.
                # Trace down from 4 m above the goal; if the ground there is closer than ~0.45 body half-lengths (min 1.2 m), lift the goal to that height (never above the surface - 1 m).
                gf28_ = g.brk(g.get('Goal'))
                trF28 = g.call(KS + ':LineTraceSingle', Start=g.vadd(g.get('Goal'), g.vec(0.0, 0.0, 400.0)), End=g.vsub(g.get('Goal'), g.vec(0.0, 0.0, 1500.0)), TraceChannel='TraceTypeQuery1', bTraceComplex=True, DrawDebugType='None', bIgnoreSelf=True)
                hz28_ = g.brk(g.pure(GS + ':BreakHitResult', Hit=trF28['OutHit'])['Location'])['Z']
                # S28f: a goal over ground that is too close to the surface (beach shelf, reef top: water column < clearance + 1 m) is pulled halfway back toward the diver, at the diver's depth
                dl28_ = g.brk(g.loc(dv))
                g.IF(g.expr('b && ((w - 100.0 - h) < max(120.0, 0.45 * HalfLen * ScaleK))', b=trF28['ReturnValue'], h=hz28_, w=g.oget(g.get('GM'), 'WaterSurfaceZ', GCP)),
                     lambda: g.set('Goal', g.vec(g.expr('(x + dx) * 0.5', x=gf28_['X'], dx=dl28_['X']), g.expr('(y + dy) * 0.5', y=gf28_['Y'], dy=dl28_['Y']), dl28_['Z'])),
                     lambda: g.IF(g.expr('b && (z < h + max(120.0, 0.45 * HalfLen * ScaleK))', b=trF28['ReturnValue'], z=gf28_['Z'], h=hz28_),
                                  lambda: g.set('Goal', g.vec(gf28_['X'], gf28_['Y'], g.expr('min(h + max(120.0, 0.45 * HalfLen * ScaleK), w - 100.0)', h=hz28_, w=g.oget(g.get('GM'), 'WaterSurfaceZ', GCP))))))
            def patrol():
                def newp():
                    ru = g.pure(KM + ':RandomUnitVector'); rb = g.brk(ru)
                    ctr = g.get('Home')   # original attr_explorer roams its own area (centring on the diver made every shark hover around the player)
                    p = g.vadd(ctr, g.vmul(g.vec(rb['X'], rb['Y'], g.expr('z * 0.16', z=rb['Z'])), g.pure(KM + ':RandomFloatInRange', Min=g.expr('max(1600.0, 9.0 * HalfLen * ScaleK)'), Max=g.expr('max(2800.0, 15.0 * HalfLen * ScaleK)'))))
                    # R23 #24: during the 30s opening calm, keep patrol waypoints far out (>= 28 m from diver)!
                    po_ = g.vsub(p, g.loc(dv))
                    p_far = g.pure(KM + ':SelectVector', A=g.vadd(g.loc(dv), g.vmul(g.vnorm(po_), 2850.0)), B=p, bPickA=g.expr('(Now < oru) && (d < 2600.0)', oru=g.oget(g.get('GM'), 'OpenRoamUntil', GCP), d=g.vlen(po_)))
                    g.set('Goal', p_far); g.set('PatrolUntil', g.expr('Now + 18.0 + 10.0 * r', r=g.pure(KM + ':RandomFloat')))
                g.IF(g.expr('(Now >= PatrolUntil) || (dd < max(650.0, 4.5 * HalfLen * ScaleK)) || ((dd < 7.5 * HalfLen * ScaleK) && ((fd + 0.25) < 0.0))', dd=g.vdist(g.get('Goal'), g.loc()), fd=g.pure(KM + ':Dot_VectorVector', A=g.pure('/Script/Engine.Actor:GetActorForwardVector'), B=g.vnorm(g.vsub(g.get('Goal'), g.loc())))), newp)
            def flee():   # R23 #163: Urgent stressed getaway — sharp evasive banking jinks + diving weave instead of calmly swimming straight into fog!
                aw_ = g.brk(g.vnorm(g.vsub(g.loc(), g.loc(dv))))
                ft23_ = g.expr('Now - FleeT0')
                k_in_ = g.expr('max(0.0, min(1.0, 1.0 - t / 2.5))', t=ft23_)
                ang_ = g.expr('FleeSide * (0.42 + 0.36 * k) + PanicAmt * 0.44 * sin(t * 3.1 + HalfLen)', k=k_in_, t=ft23_)
                g.set('Goal', g.vadd(g.loc(), g.vec(g.expr('(x * cos(a) - y * sin(a)) * 1800.0', x=aw_['X'], y=aw_['Y'], a=ang_), g.expr('(x * sin(a) + y * cos(a)) * 1800.0', x=aw_['X'], y=aw_['Y'], a=ang_),
                                                    g.expr('(0.0 - 260.0) * k + PanicAmt * 180.0 * cos(t * 2.4 + HalfLen)', k=k_in_, t=ft23_))))
                g.set('NextRetarget', g.expr('Now + 0.32'))
            def appr20():   # STEP20 surprise-approach anchor, recomputed every 0.5 s against the diver's current camera direction
                cf_ = g.brk(g.get('CamFwd')); cl_ = g.pure(KM + ':Sqrt', A=g.expr('x*x + y*y + 0.0001', x=cf_['X'], y=cf_['Y']))
                fx_ = g.expr('x / l', x=cf_['X'], l=cl_); fy_ = g.expr('y / l', y=cf_['Y'], l=cl_)
                dl_ = g.brk(g.loc(dv))
                sm_ = g.expr('s - m', s=g.oget(g.get('GM'), 'WaterSurfaceZ', GCP), m=g.oget(g.get('GM'), 'SharkSurfMarginCm', GCP))
                def pick_():
                    g.set('ApprPick', False); g.set('Rnd', g.pure(KM + ':RandomFloat'))
                    g.set('ApprSide', g.pure(KM + ':SelectFloat', A=1.0, B=-1.0, bPickA=g.expr('r < 0.5', r=g.pure(KM + ':RandomFloat'))))
                    g.IF(g.expr('Rnd < PBelow'), lambda: g.set('ApprMode', 1), lambda: g.IF(g.expr('Rnd < (PBelow + PCover)'), lambda: g.set('ApprMode', 2), lambda: g.set('ApprMode', 0)))
                    def cover_():   # a point 12-18 m out in the diver's back hemisphere that the camera cannot see (rock/wreck between), with room for the body
                        g.set('CovOK', False)
                        def cov(i):
                            def tryc():
                                g.set('CovA', g.expr('3.14159 + (i - 3.5) * 0.35 + 0.2 * r', i=i, r=g.pure(KM + ':RandomFloat')))
                                g.set('Rnd', g.pure(KM + ':RandomFloatInRange', Min=1200.0, Max=1800.0))
                                g.set('TmpV20', g.vec(g.expr('px + (fx * cos(CovA) - fy * sin(CovA)) * Rnd', px=dl_['X'], fx=fx_, fy=fy_), g.expr('py + (fx * sin(CovA) + fy * cos(CovA)) * Rnd', py=dl_['Y'], fx=fx_, fy=fy_),
                                                      g.pure(KM + ':FMin', A=g.expr('pz + z', pz=dl_['Z'], z=g.pure(KM + ':RandomFloatInRange', Min=-200.0, Max=100.0)), B=sm_)))
                                trV_ = g.call(KS + ':LineTraceSingle', Start=g.get('CamLoc'), End=g.get('TmpV20'), TraceChannel='TraceTypeQuery1', bTraceComplex=True, DrawDebugType='None', bIgnoreSelf=True)
                                trI_ = g.call(KS + ':SphereTraceSingle', Start=g.get('TmpV20'), End=g.vadd(g.get('TmpV20'), g.vec(0.0, 0.0, 5.0)), Radius=g.expr('max(80.0, HalfLen * ScaleK * 0.35)'), TraceChannel='TraceTypeQuery1', bTraceComplex=True, DrawDebugType='None', bIgnoreSelf=True)
                                g.IF(g.expr('a && !b', a=trV_['ReturnValue'], b=trI_['ReturnValue']), lambda: (g.set('CoverPt', g.get('TmpV20')), g.set('CovOK', True)))
                            g.IF(g.expr('!CovOK'), tryc)
                        g.FOR(0, 7, cov)
                        g.IF(g.expr('!CovOK'), lambda: g.set('ApprMode', 0))
                    g.IF(g.expr('ApprMode == 2'), cover_)
                    trR26 = g.call(KS + ':LineTraceSingle', Start=g.loc(dv), End=g.vsub(g.loc(dv), g.vec(0.0, 0.0, 4000.0)), TraceChannel='TraceTypeQuery1', bTraceComplex=True, DrawDebugType='None', bIgnoreSelf=True)
                    g.set('FloorZ26', g.pure(KM + ':SelectFloat', A=g.brk(g.pure(GS + ':BreakHitResult', Hit=trR26['OutHit'])['Location'])['Z'], B=g.expr('z - 4000.0', z=dl_['Z']), bPickA=trR26['ReturnValue']))
                    g.set('RiseHold', 0.0)
                    g.set('AmbHold', 0.0)   # AI29
                    surf_a19_ = g.expr('ab || (ez > (w - 380.0))', ab=g.oget(dv, 'CamAbove', DCP), ez=g.oget(dv, 'EyeZ', DCP), w=g.oget(g.get('GM'), 'WaterSurfaceZ', GCP))
                    jaws_el19_ = g.expr('IsWhite && JawsLvlOK && sf && (FloorZ26 < (w - 1400.0)) && ((Now - lj) >= jcd) && (r < jp)',
                                        sf=surf_a19_, w=g.oget(g.get('GM'), 'WaterSurfaceZ', GCP), lj=g.oget(g.get('GM'), 'LastJawsAt19', GCP), jcd=g.oget(g.get('GM'), 'JawsCD19', GCP), r=g.pure(KM + ':RandomFloat'), jp=g.oget(g.get('GM'), 'JawsProb19', GCP))
                    rise_el19_ = g.expr('!IsWhite && (z > (w - 400.0)) && (FloorZ26 < (z - 1500.0)) && (r < 0.35 * rp * RiseK)', z=dl_['Z'], w=g.oget(g.get('GM'), 'WaterSurfaceZ', GCP), r=g.pure(KM + ':RandomFloat'), rp=g.oget(g.get('GM'), 'RiseP', GCP))
                    g.IF(g.expr('ja || ri', ja=jaws_el19_, ri=rise_el19_),
                         lambda: (g.set('ApprMode', 3), g.set('CovA', g.expr('r * 6.2832', r=g.pure(KM + ':RandomFloat')))))
                    g.call(KS + ':PrintString', InString=cat(g, '[ai26] pick mode ', g.pure(KStr + ':Conv_IntToString', InInt=g.get('ApprMode')), ' floor_below ', S20(g.expr('z - FloorZ26', z=dl_['Z'])), ' diver_z ', S20(dl_['Z']), ' risek ', S20(g.get('RiseK'))), bPrintToScreen=False, bPrintToLog=True)
                g.IF(g.get('ApprPick'), pick_)
                g.IF(g.expr('(ApprMode == 3) && (z < (w - 700.0))', z=dl_['Z'], w=g.oget(g.get('GM'), 'WaterSurfaceZ', GCP)), lambda: g.set('ApprMode', 1))   # diver left the surface: ordinary from-below approach
                trD20 = g.call(KS + ':LineTraceSingle', Start=g.loc(dv), End=g.vsub(g.loc(dv), g.vec(0.0, 0.0, 900.0)), TraceChannel='TraceTypeQuery1', bTraceComplex=True, DrawDebugType='None', bIgnoreSelf=True)
                fl20 = g.pure(KM + ':SelectFloat', A=g.brk(g.pure(GS + ':BreakHitResult', Hit=trD20['OutHit'])['Location'])['Z'], B=g.expr('z - 900.0', z=dl_['Z']), bPickA=trD20['ReturnValue'])
                hz_ = g.expr('max(80.0, HalfLen * ScaleK * 0.35)')
                vb_ = g.vec(g.expr('px - fx * 1550.0 - fy * ApprSide * 550.0', px=dl_['X'], fx=fx_, fy=fy_), g.expr('py - fy * 1550.0 + fx * ApprSide * 550.0', py=dl_['Y'], fx=fx_, fy=fy_), g.expr('pz - 120.0', pz=dl_['Z']))   # R23 #160: stage further back in gloom before launching strike
                vu_ = g.vec(g.expr('px - fx * 650.0', px=dl_['X'], fx=fx_), g.expr('py - fy * 650.0', py=dl_['Y'], fy=fy_), g.expr('max(pz - 750.0, f + 150.0 + h)', pz=dl_['Z'], f=fl20, h=hz_))   # below and behind, above the seabed
                vw_ = g.vec(g.expr('px - fx * 1750.0 - fy * ApprSide * 2000.0', px=dl_['X'], fx=fx_, fy=fy_), g.expr('py - fy * 1750.0 + fx * ApprSide * 2000.0', py=dl_['Y'], fx=fx_, fy=fy_), g.expr('pz - 100.0', pz=dl_['Z']))   # wide swing round the back outside harpoon range
                a1_ = g.pure(KM + ':SelectVector', A=vu_, B=vb_, bPickA=g.expr('(ApprMode == 1) && (f < (z - 450.0))', f=fl20, z=dl_['Z']))   # 'below' only with >= 4.5 m of water under the diver
                rrad19_ = g.pure(KM + ':SelectFloat', A=260.0, B=380.0, bPickA=g.get('IsWhite'))
                vr_ = g.vec(g.expr('px + r * cos(CovA + Now * 0.18 * ApprSide)', px=dl_['X'], r=rrad19_), g.expr('py + r * sin(CovA + Now * 0.18 * ApprSide)', py=dl_['Y'], r=rrad19_), g.expr('max(pz - 1800.0, FloorZ26 + 300.0 + h)', pz=dl_['Z'], h=hz_))   # S26 + R19 deep Jaws staging directly underneath diver
                a1_ = g.pure(KM + ':SelectVector', A=vr_, B=a1_, bPickA=g.expr('ApprMode == 3'))
                a2_ = g.brk(g.pure(KM + ':SelectVector', A=g.get('CoverPt'), B=a1_, bPickA=g.expr('ApprMode == 2')))
                g.set('ApprGoal', g.vec(a2_['X'], a2_['Y'], g.pure(KM + ':FMin', A=a2_['Z'], B=sm_)))
                g.set('Goal', g.pure(KM + ':SelectVector', A=vw_, B=g.get('ApprGoal'), bPickA=g.expr('(ViewDot > 0.35) && (d < 2100.0) && (ApprMode != 2) && (ApprMode != 3)', d=g.vdist(g.loc(dv), g.loc()))))
                g.set('NextRetarget', g.expr('Now + 0.5'))
            def roam20():   # STEP20 roam: wander near where the escape ended, never closer than 22 m to the diver
                def newr():
                    rb_ = g.brk(g.pure(KM + ':RandomUnitVector'))
                    g.set('TmpV20', g.vadd(g.get('Home'), g.vmul(g.vec(rb_['X'], rb_['Y'], g.expr('z * 0.2', z=rb_['Z'])), g.pure(KM + ':RandomFloatInRange', Min=800.0, Max=1500.0))))
                    off_ = g.vsub(g.get('TmpV20'), g.loc(dv))
                    g.set('Goal', g.pure(KM + ':SelectVector', A=g.get('TmpV20'), B=g.vadd(g.loc(dv), g.vmul(g.vnorm(off_), 2600.0)), bPickA=g.expr('d >= 2200.0', d=g.vlen(off_))))
                    g.set('PatrolUntil', g.expr('Now + 6.0 + 4.0 * r', r=g.pure(KM + ':RandomFloat')))
                g.IF(g.expr('(Now >= PatrolUntil) || (dd < 450.0) || ((dd < 900.0) && ((fd + 0.3) < 0.0))', dd=g.vdist(g.get('Goal'), g.loc()), fd=g.pure(KM + ':Dot_VectorVector', A=g.pure('/Script/Engine.Actor:GetActorForwardVector'), B=g.vnorm(g.vsub(g.get('Goal'), g.loc())))), newr)
            def megret30():   # MEG30 open-water hold goal: 30-45 m from the diver, the most open of 8 directions (sphere trace from the diver), mid-water above the seabed
                dl_ = g.loc(dv); db_ = g.brk(dl_)
                sm_ = g.expr('s - m - max(100.0, 0.4 * HalfLen * ScaleK)', s=g.oget(g.get('GM'), 'WaterSurfaceZ', GCP), m=g.oget(g.get('GM'), 'SharkSurfMarginCm', GCP))
                cl_ = g.expr('max(150.0, 0.5 * HalfLen * ScaleK)')
                def pick_():
                    g.set('MegPick', False); g.set('MegBestD', -1.0); g.set('MegGoal', g.loc()); g.set('MegA', g.expr('r * 6.2832', r=g.pure(KM + ':RandomFloat'))); g.set('MegR', g.pure(KM + ':RandomFloatInRange', Min=3000.0, Max=4500.0))
                    def one(i):
                        g.set('MegCand', g.vec(g.expr('px + cos(MegA + i * 0.785) * MegR', px=db_['X'], i=i), g.expr('py + sin(MegA + i * 0.785) * MegR', py=db_['Y'], i=i), g.pure(KM + ':FMin', A=g.expr('pz + z', pz=db_['Z'], z=g.pure(KM + ':RandomFloatInRange', Min=-250.0, Max=50.0)), B=sm_)))
                        st_ = g.vadd(dl_, g.vmul(g.vnorm(g.vsub(g.get('MegCand'), dl_)), 150.0))
                        tr_ = g.call(KS + ':SphereTraceSingle', Start=st_, End=g.get('MegCand'), Radius=g.expr('max(80.0, HalfLen * ScaleK * 0.35)'), TraceChannel='TraceTypeQuery1', bTraceComplex=True, DrawDebugType='None', bIgnoreSelf=True)
                        fr_ = g.pure(KM + ':SelectFloat', A=g.vdist(st_, g.pure(GS + ':BreakHitResult', Hit=tr_['OutHit'])['Location']), B=g.vdist(st_, g.get('MegCand')), bPickA=tr_['ReturnValue'])
                        def better():
                            g.set('MegBestD', fr_)
                            k_ = g.pure(KM + ':FClamp', Value=g.expr('(f - c) / max(1.0, L)', f=fr_, c=cl_, L=g.vdist(st_, g.get('MegCand'))), Min=0.15, Max=1.0)
                            g.set('MegGoal', g.vadd(st_, g.vmul(g.vsub(g.get('MegCand'), st_), k_)))
                        g.IF(g.expr('f > MegBestD + 1.0', f=fr_), better)
                    g.FOR(0, 7, one)
                    trS_ = g.call(KS + ':LineTraceSingle', Start=g.vadd(g.get('MegGoal'), g.vec(0.0, 0.0, 400.0)), End=g.vsub(g.get('MegGoal'), g.vec(0.0, 0.0, 3000.0)), TraceChannel='TraceTypeQuery1', bTraceComplex=True, DrawDebugType='None', bIgnoreSelf=True)
                    hz_ = g.brk(g.pure(GS + ':BreakHitResult', Hit=trS_['OutHit'])['Location'])['Z']; gb_ = g.brk(g.get('MegGoal'))
                    g.IF(g.expr('b && (z < h + c)', b=trS_['ReturnValue'], z=gb_['Z'], h=hz_, c=cl_), lambda: g.set('MegGoal', g.vec(gb_['X'], gb_['Y'], g.expr('min(h + c, s)', h=hz_, c=cl_, s=sm_))))
                    g.set('MegGoalT', g.expr('Now + 5.0 + 3.0 * r', r=g.pure(KM + ':RandomFloat')))
                    g.call(KS + ':PrintString', InString=cat(g, '[meg30] goal free ', S20(g.get('MegBestD')), ' r ', S20(g.get('MegR')), ' d_diver ', S20(g.vdist(g.get('MegGoal'), dl_))), bPrintToScreen=False, bPrintToLog=True)
                g.IF(g.expr('MegPick || (Now >= MegGoalT) || (a < max(700.0, 1.5 * HalfLen * ScaleK))', a=g.vdist(g.loc(), g.get('MegGoal'))), pick_)
                g.set('Goal', g.get('MegGoal')); g.set('NextRetarget', g.expr('Now + 0.5'))
            g.IF(g.expr('(Behaviour == 1) || (Behaviour == 7)'), att, lambda: g.IF(g.expr('Behaviour == 2'), stalk, lambda: g.IF(g.expr('Behaviour == 4'), flee, lambda: g.IF(g.expr('Behaviour == 6'), appr20, lambda: g.IF(g.expr('Behaviour == 8'), roam20, lambda: g.IF(g.expr('Behaviour == 9'), megret30, patrol))))))   # MEG30   # STEP20
        g.IF(g.expr('(Now >= NextRetarget) || (Behaviour == 3) || (Behaviour == 8)'), retarget)
        # los52: line of sight to the diver (every 0.4 s); blocked while attacking/stalking -> detour via the newest point of the diver's own trail the shark can see
        # (that water is open and connected to the diver); blocked > 10 s -> reposition out of sight behind the diver (22-36 m, clear line), never hover at a wall
        def crumb_():
            g.set('CrumbT', g.expr('Now + 1.5'))
            cn_ = g.pure(KA + ':Array_Length', TargetArray=g.get('Crumbs'))
            g.IF(g.expr('n < 24', n=cn_), lambda: g.call(KA + ':Array_Add', TargetArray=g.get('Crumbs'), NewItem=g.loc(dv)), lambda: g.call(KA + ':Array_Set', TargetArray=g.get('Crumbs'), Index=g.expr('CrumbI % 24'), Item=g.loc(dv), bSizeToFit=False))
            g.set('CrumbI', g.expr('CrumbI + 1'))
        g.IF(g.expr('Now >= CrumbT'), crumb_)
        def losck_():
            g.set('LosT', g.expr('Now + 0.4'))
            trL_ = g.call(KS + ':LineTraceSingle', Start=g.loc(), End=g.loc(dv), TraceChannel='TraceTypeQuery1', bTraceComplex=True, DrawDebugType='None', bIgnoreSelf=True)
            hbL_ = g.pure(GS + ':BreakHitResult', Hit=trL_['OutHit'])
            g.set('LosOK', g.pure(KM + ':Not_PreBool', A=g.pure(KM + ':BooleanAND', A=trL_['ReturnValue'], B=g.pure(KM + ':Not_PreBool', A=g.pure(KM + ':EqualEqual_ObjectObject', A=hbL_['HitActor'], B=dv)))))
            g.set('DetFound', False)
            def det_():
                n2_ = g.pure(KA + ':Array_Length', TargetArray=g.get('Crumbs'))
                def onec(i):
                    def tryd():
                        g.set('DetGoal', g.pure(KA + ':Array_Get', TargetArray=g.get('Crumbs'), Index=g.expr('((c - 1 - i) % n + n) % n', c=g.get('CrumbI'), i=i, n=n2_))['Item'])
                        trD_ = g.call(KS + ':SphereTraceSingle', Start=g.loc(), End=g.get('DetGoal'), Radius=40.0, TraceChannel='TraceTypeQuery1', bTraceComplex=True, DrawDebugType='None', bIgnoreSelf=True)
                        g.IF(g.pure(KM + ':Not_PreBool', A=trD_['ReturnValue']), lambda: g.set('DetFound', True))
                    g.IF(g.expr('!DetFound'), tryd)
                g.FOR(0, g.expr('n - 1', n=n2_), onec)
            g.IF(g.expr('!LosOK'), det_)
            g.set('DetOn', g.get('DetFound'))
        g.IF(g.expr('Now >= LosT'), losck_)
        blk_ = g.expr('!LosOK && (((Behaviour == 1) && (Now >= AwayUntil)) || (Behaviour == 2) || ((Behaviour == 6) && (ApprMode != 2)))')   # STEP20: approach uses the trail detour too (not when lurking behind cover)
        g.set('BlockT', g.expr('(BlockT + Dt) * w', w=g.pure(KM + ':Conv_BoolToDouble', InBool=blk_)))
        g.IF(g.expr('b && DetOn', b=blk_), lambda: g.set('Goal', g.get('DetGoal')))
        def repos_():
            # R24 #07: ZERO visible warps/teleports! When blocked in tunnels/wrecks, smoothly break off to open-water Patrol along clear whiskers;
            # ONLY allow silent off-screen respawn if > 55 m away AND completely behind player's back (ViewDot < -0.25) AND blocked > 12s!
            d_rep24_ = g.vdist(g.loc(dv), g.loc())
            def steer_open24():
                fr24 = g.brk(g.pure('/Script/Engine.Actor:GetActorForwardVector'))
                rr24 = g.brk(g.pure('/Script/Engine.Actor:GetActorRightVector'))
                bs24 = g.pure(KM + ':SelectFloat', A=1.0, B=-1.0, bPickA=g.expr('AvoidBias >= 0.0'))
                g.set('Goal', g.vadd(g.loc(), g.vec(g.expr('(fx * 0.55 + rx * 0.83 * s) * 1800.0', fx=fr24['X'], rx=rr24['X'], s=bs24), g.expr('(fy * 0.55 + ry * 0.83 * s) * 1800.0', fy=fr24['Y'], ry=rr24['Y'], s=bs24), 0.0)))
                g.set('Behaviour', 3); g.set('PatrolUntil', g.expr('Now + 6.0')); g.set('NextRetarget', g.expr('Now + 2.5'))
                g.set('BlockT', 0.0)
            def offscreen_repos24():
                g.set('RepOK', False)
                dl_ = g.loc(dv); df_ = g.brk(g.pure('/Script/Engine.Actor:GetActorForwardVector', self=dv))
                def onep(i):
                    def tryp():
                        g.set('RepA', g.expr('r * 1.2', r=g.pure(KM + ':RandomFloatInRange', Min=-1.0, Max=1.0)))
                        g.set('RepR', g.pure(KM + ':RandomFloatInRange', Min=3200.0, Max=4400.0))
                        l3_ = g.pure(KM + ':Sqrt', A=g.expr('x*x + y*y + 0.0001', x=df_['X'], y=df_['Y']))
                        bx3_ = g.expr('0.0 - x / l', x=df_['X'], l=l3_); by3_ = g.expr('0.0 - y / l', y=df_['Y'], l=l3_)
                        db_ = g.brk(dl_)
                        g.set('TmpCand', g.vec(g.expr('px + (bx * cos(RepA) - by * sin(RepA)) * RepR', px=db_['X'], bx=bx3_, by=by3_), g.expr('py + (bx * sin(RepA) + by * cos(RepA)) * RepR', py=db_['Y'], bx=bx3_, by=by3_),
                                               g.pure(KM + ':FMin', A=g.expr('pz + z', pz=db_['Z'], z=g.pure(KM + ':RandomFloatInRange', Min=-300.0, Max=150.0)), B=g.expr('s - m', s=g.oget(g.get('GM'), 'WaterSurfaceZ', GCP), m=g.oget(g.get('GM'), 'SharkSurfMarginCm', GCP)))))
                        trP_ = g.call(KS + ':SphereTraceSingle', Start=g.vadd(dl_, g.vmul(g.vnorm(g.vsub(g.get('TmpCand'), dl_)), 120.0)), End=g.get('TmpCand'), Radius=90.0, TraceChannel='TraceTypeQuery1', bTraceComplex=True, DrawDebugType='None', bIgnoreSelf=True)
                        g.IF(g.pure(KM + ':Not_PreBool', A=trP_['ReturnValue']), lambda: g.set('RepOK', True))
                    g.IF(g.expr('!RepOK'), tryp)
                g.FOR(0, 11, onep)
                def doit_():
                    g.call('/Script/Engine.Actor:K2_SetActorLocation', NewLocation=g.get('TmpCand'), bSweep=False, bTeleport=True)
                    tv_ = g.brk(g.vsub(g.loc(dv), g.get('TmpCand')))
                    g.call('/Script/Engine.Actor:K2_SetActorRotation', NewRotation=g.pure(KM + ':MakeRotator', Roll=0.0, Pitch=0.0, Yaw=g.pure(KM + ':DegAtan2', Y=tv_['Y'], X=tv_['X'])), bTeleportPhysics=False)
                    g.set('Home', g.get('TmpCand')); g.set('LosT', 0.0); g.set('DetOn', False); g.set('YawVel', 0.0)
                g.IF(g.get('RepOK'), doit_)
                g.set('BlockT', 0.0)
            g.IF(g.expr('(BlockT > 12.0) && (d > 5500.0) && (ViewDot < (0.0 - 0.25))', d=d_rep24_), offscreen_repos24, steer_open24)
        g.IF(g.expr('BlockT > 4.5'), repos_)
        g.IF(g.expr('Now >= LogLosT'), lambda: (g.set('LogLosT', g.expr('Now + 2.0')), g.call(KS + ':PrintString', InString=cat(g, '[los] ', g.pure('/Script/Engine.KismetStringLibrary:Conv_BoolToString', InBool=g.get('LosOK')), ' det ', g.pure('/Script/Engine.KismetStringLibrary:Conv_BoolToString', InBool=g.get('DetOn')), ' blockT ', g.pure('/Script/Engine.KismetStringLibrary:Conv_DoubleToString', InDouble=g.get('BlockT')), ' beh ', g.pure('/Script/Engine.KismetStringLibrary:Conv_IntToString', InInt=g.get('Behaviour'))), bPrintToScreen=False, bPrintToLog=True)))
        # steering with yaw/pitch rate limits, constant cruise speed
        to = g.vsub(g.get('Goal'), g.loc())
        want = g.pure(KM + ':Conv_VectorToRotator', InVec=to)
        cur = g.pure('/Script/Engine.Actor:K2_GetActorRotation')
        wb = g.pure(KM + ':BreakRotator', InRot=want); cb = g.pure(KM + ':BreakRotator', InRot=cur)
        dy = g.pure(KM + ':NormalizeAxis', Angle=g.expr('a - b', a=wb['Yaw'], b=cb['Yaw']))
        g.set('SB30', 0.0)   # R24: Retired point-blank side-bite spin override (ballistic overshoot/pull-out handles close misses cleanly!)
        # R24 #05/#06: 15-FOOT (>= 460..1150 cm) MULTI-WHISKER ANTICIPATORY TERRAIN/WALL CUSHION!
        # Center (1050..1400 cm), inner L/R +-24 deg (820..1080 cm), outer L/R +-52 deg (660..880 cm), forward-up/down +-26 deg (600..800 cm), plus vertical seabed/ceiling probes!
        def avoid_probe():
            fr = g.pure('/Script/Engine.Actor:K2_GetActorRotation')
            fv = g.pure(KM + ':GetForwardVector', InRot=fr); rv = g.pure(KM + ':GetRightVector', InRot=fr); uv = g.pure(KM + ':GetUpVector', InRot=fr)
            fb = g.brk(fv); rb = g.brk(rv); ub = g.brk(uv)
            origin = g.vadd(g.loc(), g.vmul(fv, g.expr('max(60.0, HalfLen * ScaleK * 0.30)')))
            plen = g.pure(KM + ':FClamp', Value=g.expr('max(1050.0, 3.0 * HalfLen * ScaleK + 2.4 * Speed * SpdS)'), Min=1050.0, Max=1450.0)
            plen_in = g.expr('p * 0.82', p=plen)
            plen_out = g.expr('p * 0.65', p=plen)
            plen_v = g.expr('max(580.0, p * 0.60)', p=plen)
            # +-24 deg inner whiskers (cos=0.9135, sin=0.4067), +-52 deg outer whiskers (cos=0.6157, sin=0.7880), +-26 deg pitch whiskers (cos=0.8988, sin=0.4384)
            dL1 = g.vec(g.expr('fx * 0.9135 - rx * 0.4067', fx=fb['X'], rx=rb['X']), g.expr('fy * 0.9135 - ry * 0.4067', fy=fb['Y'], ry=rb['Y']), g.expr('fz * 0.9135 - rz * 0.4067', fz=fb['Z'], rz=rb['Z']))
            dR1 = g.vec(g.expr('fx * 0.9135 + rx * 0.4067', fx=fb['X'], rx=rb['X']), g.expr('fy * 0.9135 + ry * 0.4067', fy=fb['Y'], ry=rb['Y']), g.expr('fz * 0.9135 + rz * 0.4067', fz=fb['Z'], rz=rb['Z']))
            dL2 = g.vec(g.expr('fx * 0.6157 - rx * 0.7880', fx=fb['X'], rx=rb['X']), g.expr('fy * 0.6157 - ry * 0.7880', fy=fb['Y'], ry=rb['Y']), g.expr('fz * 0.6157 - rz * 0.7880', fz=fb['Z'], rz=rb['Z']))
            dR2 = g.vec(g.expr('fx * 0.6157 + rx * 0.7880', fx=fb['X'], rx=rb['X']), g.expr('fy * 0.6157 + ry * 0.7880', fy=fb['Y'], ry=rb['Y']), g.expr('fz * 0.6157 + rz * 0.7880', fz=fb['Z'], rz=rb['Z']))
            dFU = g.vec(g.expr('fx * 0.8988 + ux * 0.4384', fx=fb['X'], ux=ub['X']), g.expr('fy * 0.8988 + uy * 0.4384', fy=fb['Y'], uy=ub['Y']), g.expr('fz * 0.8988 + uz * 0.4384', fz=fb['Z'], uz=ub['Z']))
            dFD = g.vec(g.expr('fx * 0.8988 - ux * 0.4384', fx=fb['X'], ux=ub['X']), g.expr('fy * 0.8988 - uy * 0.4384', fy=fb['Y'], uy=ub['Y']), g.expr('fz * 0.8988 - uz * 0.4384', fz=fb['Z'], uz=ub['Z']))
            trC  = g.call(KS + ':LineTraceSingle', Start=origin, End=g.vadd(origin, g.vmul(fv, plen)), TraceChannel='TraceTypeQuery1', bTraceComplex=True, DrawDebugType='None', bIgnoreSelf=True)
            trL1 = g.call(KS + ':LineTraceSingle', Start=origin, End=g.vadd(origin, g.vmul(g.vnorm(dL1), plen_in)), TraceChannel='TraceTypeQuery1', bTraceComplex=True, DrawDebugType='None', bIgnoreSelf=True)
            trR1 = g.call(KS + ':LineTraceSingle', Start=origin, End=g.vadd(origin, g.vmul(g.vnorm(dR1), plen_in)), TraceChannel='TraceTypeQuery1', bTraceComplex=True, DrawDebugType='None', bIgnoreSelf=True)
            trL2 = g.call(KS + ':LineTraceSingle', Start=origin, End=g.vadd(origin, g.vmul(g.vnorm(dL2), plen_out)), TraceChannel='TraceTypeQuery1', bTraceComplex=True, DrawDebugType='None', bIgnoreSelf=True)
            trR2 = g.call(KS + ':LineTraceSingle', Start=origin, End=g.vadd(origin, g.vmul(g.vnorm(dR2), plen_out)), TraceChannel='TraceTypeQuery1', bTraceComplex=True, DrawDebugType='None', bIgnoreSelf=True)
            trFU = g.call(KS + ':LineTraceSingle', Start=origin, End=g.vadd(origin, g.vmul(g.vnorm(dFU), plen_v)), TraceChannel='TraceTypeQuery1', bTraceComplex=True, DrawDebugType='None', bIgnoreSelf=True)
            trFD = g.call(KS + ':LineTraceSingle', Start=origin, End=g.vadd(origin, g.vmul(g.vnorm(dFD), plen_v)), TraceChannel='TraceTypeQuery1', bTraceComplex=True, DrawDebugType='None', bIgnoreSelf=True)
            hbC  = g.pure(GS + ':BreakHitResult', Hit=trC['OutHit'])
            hbL1 = g.pure(GS + ':BreakHitResult', Hit=trL1['OutHit']); hbR1 = g.pure(GS + ':BreakHitResult', Hit=trR1['OutHit'])
            hbL2 = g.pure(GS + ':BreakHitResult', Hit=trL2['OutHit']); hbR2 = g.pure(GS + ':BreakHitResult', Hit=trR2['OutHit'])
            hbFU = g.pure(GS + ':BreakHitResult', Hit=trFU['OutHit']); hbFD = g.pure(GS + ':BreakHitResult', Hit=trFD['OutHit'])
            nd29c = lambda tr, hb: g.pure(KM + ':BooleanAND', A=tr['ReturnValue'], B=g.pure(KM + ':Not_PreBool', A=g.pure(KM + ':EqualEqual_ObjectObject', A=hb['HitActor'], B=dv)))
            distC  = g.pure(KM + ':SelectFloat', A=g.vdist(origin, hbC['Location']),  B=plen,     bPickA=nd29c(trC, hbC))
            distL1 = g.pure(KM + ':SelectFloat', A=g.vdist(origin, hbL1['Location']), B=plen_in,  bPickA=nd29c(trL1, hbL1))
            distR1 = g.pure(KM + ':SelectFloat', A=g.vdist(origin, hbR1['Location']), B=plen_in,  bPickA=nd29c(trR1, hbR1))
            distL2 = g.pure(KM + ':SelectFloat', A=g.vdist(origin, hbL2['Location']), B=plen_out, bPickA=nd29c(trL2, hbL2))
            distR2 = g.pure(KM + ':SelectFloat', A=g.vdist(origin, hbR2['Location']), B=plen_out, bPickA=nd29c(trR2, hbR2))
            distFU = g.pure(KM + ':SelectFloat', A=g.vdist(origin, hbFU['Location']), B=plen_v,   bPickA=nd29c(trFU, hbFU))
            distFD = g.pure(KM + ':SelectFloat', A=g.vdist(origin, hbFD['Location']), B=plen_v,   bPickA=nd29c(trFD, hbFD))
            # Anticipatory strength: begins smoothly at ~34 ft (1050 cm) and reaches 1.0 at the hard 15 ft (460 cm) cushion!
            sC  = g.pure(KM + ':FClamp', Value=g.expr('(p - d) / max(1.0, p - 460.0)', p=plen, d=distC), Min=0.0, Max=1.0)
            sIn = g.pure(KM + ':FClamp', Value=g.expr('(p - min(l, r)) / max(1.0, p - 440.0)', p=plen_in, l=distL1, r=distR1), Min=0.0, Max=1.0)
            sOut = g.pure(KM + ':FClamp', Value=g.expr('(480.0 - min(l, r)) / 240.0', l=distL2, r=distR2), Min=0.0, Max=1.0)
            fdC = g.pure(KM + ':FClamp', Value=g.expr('(p - d) / max(1.0, p - 280.0)', p=plen_v, d=distFD), Min=0.0, Max=1.0)
            fuC = g.pure(KM + ':FClamp', Value=g.expr('(p - d) / max(1.0, p - 260.0)', p=plen_v, d=distFU), Min=0.0, Max=1.0)
            # R27 #11: Detect if diver is touching/near seabed (< 320 cm above ground) during active attack -> relax ONLY floor repulsion so sharks can swoop down and bite!
            trDvFl27 = g.call(KS + ':LineTraceSingle', Start=g.loc(dv), End=g.vsub(g.loc(dv), g.vec(0.0, 0.0, 320.0)), TraceChannel='TraceTypeQuery1', bTraceComplex=True, DrawDebugType='None', bIgnoreSelf=True)
            hbDvFl27 = g.pure(GS + ':BreakHitResult', Hit=trDvFl27['OutHit'])
            dv_fl27 = g.pure(KM + ':BooleanAND', A=trDvFl27['ReturnValue'], B=g.pure(KM + ':Not_PreBool', A=g.pure(KM + ':EqualEqual_ObjectObject', A=hbDvFl27['HitActor'], B=dv)))
            fl_atk27 = b2f(g, g.expr('(Behaviour == 1) && (Now >= AwayUntil) && !GrabOn && !Dead && LosOK && (d < 1600.0) && df', d=g.vdist(g.loc(dv), g.loc()), df=dv_fl27))
            g.set('FloorAtk27', fl_atk27)
            rawS = g.pure(KM + ':FMax', A=sC, B=g.pure(KM + ':FMax', A=g.expr('0.90 * s', s=sIn), B=g.pure(KM + ':FMax', A=g.expr('0.72 * s', s=sOut), B=g.expr('0.68 * f * (1.0 - 0.85 * fa)', f=fdC, fa=fl_atk27))))
            # Weighted L vs R openness + hysteresis so sharks carve ONE clean sweeping arc around walls/tunnels (ZERO left-right twitch!)
            openL = g.expr('0.62 * l1 + 0.38 * l2', l1=distL1, l2=distL2)
            openR = g.expr('0.62 * r1 + 0.38 * r2', r1=distR1, r2=distR2)
            rawB0 = g.pure(KM + ':FClamp', Value=g.expr('(r - l) / max(1.0, p * 0.20)', r=openR, l=openL, p=plen_in), Min=-1.0, Max=1.0)
            keepB = g.pure(KM + ':SelectFloat', A=1.0, B=-1.0, bPickA=g.expr('AvoidBias >= 0.0'))
            pickB = g.pure(KM + ':SelectFloat', A=keepB, B=g.pure(KM + ':SelectFloat', A=1.0, B=-1.0, bPickA=g.expr('r >= l', r=openR, l=openL)), bPickA=g.expr('abs(AvoidBias) > 0.15'))
            rawB = g.pure(KM + ':SelectFloat', A=pickB, B=rawB0, bPickA=g.expr('(s > 0.15) && (abs(b) < 0.24)', s=rawS, b=rawB0))
            # Tight-tunnel detection (both sides enclosed -> smoothly moderate speed in L_CubaCaves so large sharks glide calmly!)
            tt_raw24_ = g.pure(KM + ':FClamp', Value=g.expr('1.0 - (l + r) / max(1.0, 1.55 * p)', l=openL, r=openR, p=plen_in), Min=0.0, Max=1.0)
            g.set('TunnelTight24', g.pure(KM + ':FInterpTo', Current=g.get('TunnelTight24'), Target=tt_raw24_, DeltaTime=g.get('Dt'), InterpSpeed=2.0))
            # Vertical probes (seabed & cave ceiling/wreck overhangs -> smooth pitch clearance; relaxed when diving to bite grounded diver!)
            vlen_ = g.expr('max(340.0, AvoidR * 1.25)')
            vdn30 = g.expr('max(480.0, 1.0 * HalfLen * ScaleK + 180.0)')
            trU = g.call(KS + ':LineTraceSingle', Start=g.loc(), End=g.vadd(g.loc(), g.vec(0.0, 0.0, vlen_)), TraceChannel='TraceTypeQuery1', bTraceComplex=True, DrawDebugType='None', bIgnoreSelf=True)
            trD = g.call(KS + ':LineTraceSingle', Start=g.loc(), End=g.vsub(g.loc(), g.vec(0.0, 0.0, vdn30)), TraceChannel='TraceTypeQuery1', bTraceComplex=True, DrawDebugType='None', bIgnoreSelf=True)
            hbU = g.pure(GS + ':BreakHitResult', Hit=trU['OutHit']); hbD = g.pure(GS + ':BreakHitResult', Hit=trD['OutHit'])
            upC = g.pure(KM + ':SelectFloat', A=g.expr('1.0 - d / l', d=g.vdist(g.loc(), hbU['Location']), l=vlen_), B=0.0, bPickA=nd29c(trU, hbU))
            dnC = g.pure(KM + ':SelectFloat', A=g.expr('1.0 - d / l', d=g.vdist(g.loc(), hbD['Location']), l=vdn30), B=0.0, bPickA=nd29c(trD, hbD))
            g.set('AvoidPitch', g.pure(KM + ':FInterpTo', Current=g.get('AvoidPitch'), Target=g.expr('max(d, fd) * (1.0 - 0.78 * fa) - max(u, fu)', d=dnC, fd=fdC, u=upC, fu=fuC, fa=fl_atk27), DeltaTime=g.get('Dt'), InterpSpeed=2.8))
            g.set('AvoidC', distC)
            g.set('AvoidStr', g.pure(KM + ':FInterpTo', Current=g.get('AvoidStr'), Target=rawS, DeltaTime=g.get('Dt'), InterpSpeed=3.2))
            g.set('AvoidBias', g.pure(KM + ':FInterpTo', Current=g.get('AvoidBias'), Target=rawB, DeltaTime=g.get('Dt'), InterpSpeed=2.6))
        def avoid_clear():
            g.set('AvoidStr', g.pure(KM + ':FInterpTo', Current=g.get('AvoidStr'), Target=0.0, DeltaTime=g.get('Dt'), InterpSpeed=2.4))
            g.set('AvoidBias', g.pure(KM + ':FInterpTo', Current=g.get('AvoidBias'), Target=0.0, DeltaTime=g.get('Dt'), InterpSpeed=2.4))
            g.set('AvoidPitch', g.pure(KM + ':FInterpTo', Current=g.get('AvoidPitch'), Target=0.0, DeltaTime=g.get('Dt'), InterpSpeed=2.2))
            g.set('TunnelTight24', g.pure(KM + ':FInterpTo', Current=g.get('TunnelTight24'), Target=0.0, DeltaTime=g.get('Dt'), InterpSpeed=2.0))
        g.IF(g.expr('Behaviour != 5'), avoid_probe, avoid_clear)
        # R32 (Bug 00315): Smooth 3-point capsule avoidance around Whales & Orcas (head/mid/tail) so sharks NEVER swim through whales!
        g.set('WAvoidYaw32', 0.0); g.set('WAvoidPit32', 0.0); g.set('WAvoidPush32', g.vec(0.0, 0.0, 0.0))
        def whale_avoid32():
            sh_l32 = g.loc()
            sh_r32 = g.pure('/Script/Engine.Actor:GetActorRightVector')
            def one_wh32(wel, wi):
                def chk_wh32():
                    wl32 = g.loc(wel)
                    wf32 = g.pure('/Script/Engine.Actor:GetActorForwardVector', self=wel)
                    for seg_ in (0.0, 460.0, -460.0):
                        pt32 = wl32 if seg_ == 0.0 else g.vadd(wl32, g.vmul(wf32, seg_))
                        dv32 = g.vsub(sh_l32, pt32)
                        dw32 = g.pure(KM + ':VSize', A=dv32)
                        def rep32():
                            dn32 = g.vnorm(dv32)
                            wk32 = g.pure(KM + ':FClamp', Value=g.expr('(960.0 - d) / 480.0', d=dw32), Min=0.0, Max=1.0)
                            rd32 = g.vdot(dn32, sh_r32)
                            sgn32 = g.pure(KM + ':SelectFloat', A=1.0, B=-1.0, bPickA=g.expr('r >= 0.0', r=rd32))
                            g.set('WAvoidYaw32', g.pure(KM + ':FClamp', Value=g.expr('WAvoidYaw32 + s * w * 95.0', s=sgn32, w=wk32), Min=-120.0, Max=120.0))
                            g.set('WAvoidPit32', g.pure(KM + ':FClamp', Value=g.expr('WAvoidPit32 + z * w * 32.0', z=g.brk(dn32)['Z'], w=wk32), Min=-36.0, Max=36.0))
                            pk32 = g.pure(KM + ':FClamp', Value=g.expr('(520.0 - d) / 240.0', d=dw32), Min=0.0, Max=1.0)
                            g.IF(g.expr('p > 0.01', p=pk32), lambda: g.set('WAvoidPush32', g.vadd(g.get('WAvoidPush32'), g.vmul(dn32, g.expr('p * 420.0', p=pk32)))))
                        g.IF(g.expr('d < 960.0', d=dw32), rep32)
                g.IF(g.pure(KS + ':IsValid', Object=wel), chk_wh32)
            g.FOREACH(g.oget(g.get('GM'), 'Whales32', GCP), one_wh32)
        g.IF(g.expr('(Behaviour != 5) && !GrabOn'), whale_avoid32)
        # R39 (v1.0.9): Committed close-range homing window (1150 -> 700 cm) suppresses spurious horizontal wall push when LOS to diver is clear!
        dd_ev19_ = g.vdist(g.loc(dv), g.loc())
        commit39_ = b2f(g, g.expr('(Behaviour == 1) && (Now >= AwayUntil) && !Fakeout39 && !GrabOn && !Dead'))
        close39_ = g.expr('c * max(0.0, min(1.0, (1150.0 - d) / 450.0))', c=commit39_, d=dd_ev19_)
        av_k39_ = g.expr('AvoidStr * (1.0 - 0.65 * cl * los)', cl=close39_, los=b2f(g, g.get('LosOK')))
        dy = g.expr('d + WAvoidYaw32', d=dy)
        dy = g.expr('d * (1.0 - 0.88 * av) + AvoidBias * av * 98.0', d=dy, av=av_k39_)   # max ~32 deg heading pull at full strength ÃƒÂ¢Ã¢â€šÂ¬Ã¢â‚¬Â within one YawRate second, no snap
        # AI29 wall U-turn (HOLD gate AiV29): smooth eased envelope (0.22s in, 0.38s out) instead of hard 0/1 snap!
        def uturn29():
            g.set('UTurnT0', g.get('Now')); g.set('UTurnSgn', g.pure(KM + ':SelectFloat', A=1.0, B=-1.0, bPickA=g.expr('AvoidBias >= 0.0')))
            g.IF(g.expr('UTurnSgn > 0.0'), lambda: clip21('A21_UTurn_R', 1.2), lambda: clip21('A21_UTurn_L', 1.2))
            g.call(KS + ':PrintString', InString=cat(g, '[ai29] wall uturn sgn ', S20(g.get('UTurnSgn')), ' c ', S20(g.get('AvoidC')), ' beh ', g.pure(KStr + ':Conv_IntToString', InInt=g.get('Behaviour'))), bPrintToScreen=False, bPrintToLog=True)
        g.IF(g.expr('(q > 0.5) && (Behaviour != 5) && (Now >= StuckEscUntil35) && !((cl > 0.35) && LosOK) && ((Now - UTurnT0) > 4.5) && (AvoidStr > 0.72) && (AvoidC < max(440.0, 1.5 * HalfLen * ScaleK + 180.0)) && ((Now - BiteT0) > 1.6) && ((Now - LungeT0) > 1.6)', q=g.oget(g.get('GM'), 'AiV29', GCP), cl=close39_), uturn29)
        utt29_ = g.expr('Now - UTurnT0')
        ut29_ = g.expr('e * min(1.0, max(0.0, t / 0.28)) * min(1.0, max(0.0, (1.45 - t) / 0.45))', e=b2f(g, g.expr('(q > 0.5) && (t >= 0.0) && (t < 1.45)', q=g.oget(g.get('GM'), 'AiV29', GCP), t=utt29_)), t=utt29_)
        dy = g.expr('d * (1.0 - u) + u * UTurnSgn * 135.0', d=dy, u=ut29_)
        # R19 NON-SNAKEY 3D LOCOMOTION + SMALL/LARGE COMBAT IDENTITY + JAWS VERTICAL SURGE!
        ja19_ = b2f(g, g.expr('JawsAmbush && (Behaviour == 1) && (Now >= AwayUntil) && !GrabOn'))
        sm19_ = b2f(g, g.get('IsSmall'))
        lg19_ = b2f(g, g.get('IsLarge'))
        mg19_ = b2f(g, g.get('MegAI'))
        # R23 #10: Removed erratic sine/cosine ev19_ wobble so Mako & all small sharks swim purposeful muscular arcs!
        # R21: During steep Jaws vertical climb (Pitch > 25 deg), align shark Yaw -> DiverYaw + 180 deg
        # so shark dorsal/snout matches the player's front perspective (upper jaw TOP, lower jaw BOTTOM — never upside down!)
        dvr19_ = g.pure(KM + ':BreakRotator', InRot=g.pure('/Script/Engine.Pawn:GetControlRotation', self=dv))
        jdy19_ = g.pure(KM + ':BreakRotator', InRot=g.pure(KM + ':NormalizedDeltaRotator', A=g.pure(KM + ':MakeRotator', Roll=0.0, Pitch=0.0, Yaw=g.expr('y + 180.0', y=dvr19_['Yaw'])), B=g.pure(KM + ':MakeRotator', Roll=0.0, Pitch=0.0, Yaw=cb['Yaw'])))['Yaw']
        jaw_al19_ = g.expr('ja * max(0.0, min(1.0, (p - 25.0) / 30.0))', ja=ja19_, p=cb['Pitch'])
        dy = g.expr('d * (1.0 - w) + j * w', d=dy, j=jdy19_, w=jaw_al19_)
        # R23 #10/#11: Wider muscular turning radius & smoother angular damping (no dime-spinning!)
        radk19_ = g.expr('(3.4 - 1.7 * a) * (1.0 - sm) + (2.55 - 1.15 * a) * sm', a=b2f(g, g.expr('Behaviour == 1')), sm=sm19_)
        ycap_ = g.expr('min(YawRate, 57.3 * max(Speed * SpdS, 60.0) / max(130.0, rk * hm))', rk=radk19_, hm=g.pure(KM + ':SelectFloat', A=g.expr('min(HalfLen * ScaleK, 450.0)'), B=g.expr('HalfLen * ScaleK'), bPickA=g.get('MegAI')))
        ycap_ = g.expr('c * (1.0 + 0.8 * w)', c=ycap_, w=b2f(g, g.expr('(Now - FlinchT0) < 1.5')))
        ycap_ = g.expr('c * (1.0 + 1.5 * w)', c=ycap_, w=b2f(g, g.expr('(Now - LungeT0) < 1.6')))
        ycap_ = g.expr('c * (1.0 + 1.6 * w)', c=ycap_, w=ut29_)
        ycap_ = g.expr('c * (1.0 + SB30)', c=ycap_)
        ycap_ = g.expr('c * (1.0 + 0.8 * AvoidStr * max(0.0, min(1.0, (AvoidStr - 0.25) / 0.50)))', c=ycap_)
        # R39 (v1.0.9): Keep ballistic -36% sweep-by clamp ONLY on Fakeout39; BOOST close-range homing authority on committed strikes so sharks lock cleanly head-on!
        bal_k24_ = g.expr('a * max(0.0, min(1.0, (620.0 - d) / 300.0))', a=b2f(g, g.expr('(Behaviour == 1) && (Now >= AwayUntil) && Fakeout39 && !GrabOn && !JawsAmbush')), d=dd_ev19_)
        ycap_ = g.expr('c * (1.0 - 0.36 * b)', c=ycap_, b=bal_k24_)
        ycap_ = g.expr('max(c * (1.0 + 0.55 * cl), 85.0 * cl * (1.0 - 0.30 * mg))', c=ycap_, cl=close39_, mg=mg19_)
        ph26_ = g.expr('Now - BiteT0')
        ycap_ = g.expr('c * (1.0 - 0.9 * h0) + 75.0 * h1', c=ycap_, h0=b2f(g, g.expr('(AtkVar == 2) && (t < 1.8)', t=ph26_)), h1=b2f(g, g.expr('(AtkVar == 2) && (t > 0.6) && (t < 1.8)', t=ph26_)))
        ycap_ = g.expr('c + v * max(0.0, 80.0 - c)', c=ycap_, v=b2f(g, g.expr('(AtkVar != 2) && (t >= 0.0) && (t < 1.6)', t=ph26_)))
        ycap_ = g.expr('c + v * max(0.0, 140.0 - c)', c=ycap_, v=g.expr('b * max(0.0, min(1.0, (p - 30.0) / 25.0))', b=b2f(g, g.expr('RiseOn && (Behaviour == 1) && (Now >= AwayUntil)')), p=cb['Pitch']))
        ycap_ = g.expr('c + w * max(0.0, 210.0 - c)', c=ycap_, w=jaw_al19_)
        ry18_ = g.pure(KM + ':SelectFloat', A=20.0, B=g.pure(KM + ':SelectFloat', A=28.0, B=44.0, bPickA=g.expr('(Behaviour == 1) || (u > 0.1) || ((Now - FlinchT0) < 1.5)', u=ut29_)), bPickA=g.expr('cl > 0.35', cl=close39_))
        cmd = g.pure(KM + ':FClamp', Value=g.expr('d * c / r', d=dy, c=ycap_, r=ry18_), Min=g.expr('0.0 - c', c=ycap_), Max=ycap_)
        yvspd18_ = g.expr('(2.2 + 1.5 * a + 3.0 * cl + 1.2 * u + 1.0 * AvoidStr) * (1.0 + 0.18 * sm) * (1.0 - 0.25 * mg)', a=b2f(g, g.expr('Behaviour == 1')), cl=close39_, u=ut29_, sm=sm19_, mg=mg19_)
        g.set('YawVel', g.pure(KM + ':FInterpTo', Current=g.get('YawVel'), Target=cmd, DeltaTime=g.get('Dt'), InterpSpeed=yvspd18_))
        # Material BENDARC kept for legacy non-BoneBend fallback only (zeroed when BoneBend=True)
        g.set('BendS', g.pure(KM + ':FInterpTo', Current=g.get('BendS'), Target=g.pure(KM + ':FClamp', Value=g.expr('YawVel / 57.3 * 2.0 * HalfLen * ScaleK / max(Speed * SpdS, 60.0)'), Min=-1.0, Max=1.0), DeltaTime=g.get('Dt'), InterpSpeed=3.2))
        g.set('Tw58E', 1.0); g.set('Tw58I', 1.0)   # R19: retired snakey Twist58 turn-decay wiggle
        bend28(g, b2f)
        ny = g.expr('c + YawVel * Dt', c=cb['Yaw'])
        rv26_ = g.expr('b * max(0.0, min(1.0, 1.0 - (d - HalfLen * ScaleK) / 700.0))', b=b2f(g, g.expr('(AtkVar == 3) && (Behaviour == 1) && (Now >= AwayUntil)')), d=dd_ev19_)
        # R19+R23+R31 (Bug 00298): smooth natural banking strictly proportional to YawVel + restrained panic roll (damped to 0 during vertical Jaws breach!)
        g.set('BankDeg', g.pure(KM + ':FInterpTo', Current=g.get('BankDeg'), Target=g.pure(KM + ':FClamp', Value=g.expr('(YawVel * (0.34 + 0.06 * sm) * (1.0 - 0.22 * mg) + 50.0 * r * ApprSide + PanicAmt * 4.5 * sin(Now * 5.2 + HalfLen)) * (1.0 - ja)', sm=sm19_, mg=mg19_, r=rv26_, ja=ja19_), Min=g.expr('0.0 - 30.0 - 25.0 * r', r=rv26_), Max=g.expr('30.0 + 25.0 * r', r=rv26_)), DeltaTime=g.get('Dt'), InterpSpeed=g.expr('2.4 + 1.4 * r + 2.0 * ja + 1.8 * PanicAmt', r=rv26_, ja=ja19_)))
        g.IF(g.expr('RiseOn && (Behaviour != 1)'), lambda: (g.set('RiseOn', False), g.set('RiseEnd', g.get('Now'))))
        ri26_ = b2f(g, g.get('RiseOn')); rr26_ = b2f(g, g.expr('RiseOn || ((Now - RiseEnd) < 2.5)'))
        sf26_ = g.expr('(w - 125.0 - z) / max(80.0, 1.25 * HalfLen * ScaleK)', w=g.oget(g.get('GM'), 'WaterSurfaceZ', GCP), z=g.brk(g.loc())['Z'])
        pu26_base_ = g.pure(KM + ':FMin', A=g.expr('52.0 + 30.0 * r', r=ri26_), B=g.expr('max(4.0, 82.0 * max(0.0, s))', s=sf26_))
        pu26_ = g.pure(KM + ':SelectFloat', A=85.0, B=pu26_base_, bPickA=g.expr('ja > 0.5', ja=ja19_))   # R19: Jaws breach holds +75..+85 deg all the way to surface impact!
        tp = g.pure(KM + ':FClamp', Value=g.expr('p + AvoidPitch * 42.0 * (1.0 - 0.85 * r) * (1.0 - 0.55 * cl * los) + WAvoidPit32', p=wb['Pitch'], r=ri26_, cl=close39_, los=b2f(g, g.get('LosOK'))), Min=-55.0, Max=pu26_)
        maxp18_ = g.expr('max(PitchRate + 28.0 * cl, max(82.0 * r, 115.0 * ja))', cl=close39_, r=rr26_, ja=ja19_)
        pcmd18_ = g.pure(KM + ':FClamp', Value=g.expr('(t - c) * m / 22.0', t=tp, c=cb['Pitch'], m=maxp18_), Min=g.expr('0.0 - m', m=maxp18_), Max=maxp18_)
        g.set('PitchVel', g.pure(KM + ':FInterpTo', Current=g.get('PitchVel'), Target=pcmd18_, DeltaTime=g.get('Dt'), InterpSpeed=g.expr('2.8 + 2.2 * cl + 1.8 * r + 2.4 * ja + 0.6 * sm', cl=close39_, r=rr26_, ja=ja19_, sm=sm19_)))
        np_ = g.pure(KM + ':FClamp', Value=g.expr('c + PitchVel * Dt', c=cb['Pitch']), Min=-55.0, Max=pu26_)
        # R23 #11 Head-Led Steering Contract -> ABP_Spine54_* (+Right / -Left, +Up / -Down): head & neck proactively point INTO where the shark wants to swim!
        hsy_tgt23_ = g.pure(KM + ':FClamp', Value=g.expr('(d * 0.48 + YawVel * 0.14) * (1.0 - gr)', d=dy, gr=b2f(g, g.get('GrabOn'))), Min=-25.0, Max=25.0)
        g.set('HeadSteerYaw', g.pure(KM + ':FInterpTo', Current=g.get('HeadSteerYaw'), Target=hsy_tgt23_, DeltaTime=g.get('Dt'), InterpSpeed=6.5))
        hsp_tgt23_ = g.pure(KM + ':FClamp', Value=g.expr('((t - c) * 0.55 + PitchVel * 0.12 + 12.0 * ja) * (1.0 - gr)', t=tp, c=cb['Pitch'], ja=ja19_, gr=b2f(g, g.get('GrabOn'))), Min=-20.0, Max=20.0)
        g.set('HeadSteerPitch', g.pure(KM + ':FInterpTo', Current=g.get('HeadSteerPitch'), Target=hsp_tgt23_, DeltaTime=g.get('Dt'), InterpSpeed=6.0))
        g.set('PitchLead', 0.0); g.set('YawLead', 0.0)
        g.call('/Script/Engine.Actor:K2_SetActorRotation', NewRotation=g.pure(KM + ':MakeRotator', Roll=g.get('BankDeg'), Pitch=np_, Yaw=ny), bTeleportPhysics=False)
        g.set('Sp54On', 0.0); g.set('AnimEnable', 1.0)   # R19: retired old snakey sp54_ sine/lag loop; rebuilt 16-bone ABP_Spine54 reads clean 9-var physics contract!
        # ---- fear presentation (timings / damage untouched): lazy glides while stalking, an eerie hang before the charge,
        # explosive final burst, head lifted at the camera, violent head-shake on the bite, thrash when speared
        g.IF(g.expr('(Behaviour == 1) && (PrevBeh != 1)'), lambda: g.set('AtkT0', g.get('Now')))
        g.set('PrevBeh', g.get('Behaviour'))
        dd_ = dd_ev19_
        ta_ = g.expr('Now - AtkT0')
        atk_ = b2f(g, g.expr('Behaviour == 1'))
        # R24 #07: ZERO pause-before-warp! Removed 0.3x hang_ stall completely so sharks transition smoothly into acceleration surges!
        hang_ = 0.0
        burst_ = g.expr('a * b * (1.0 - w)', a=atk_, w=b2f(g, g.expr('Now < AwayUntil')), b=b2f(g, g.expr('d < max(1200.0, 2.2 * HalfLen * ScaleK * mg)', d=dd_, mg=mg19_)))
        aw_ = b2f(g, g.expr('Now < AwayUntil'))
        # CHASE31 (author): a committed strike must outrun the diver (Uber Fins 241.5 cm/s) -> SpdS floor while the diver swims away; approach keeps pace
        vd31_ = g.pure('/Script/Engine.Actor:GetVelocity', self=dv)
        vm31_ = g.expr('s * (1.0 + m)', s=g.oget(dv, 'SwimSpeed', DCP), m=g.oget(g.get('GM'), 'SpeedModSum', GCP))
        rc31_ = g.expr('max(0.0, min(r, 1.1 * m))', r=g.vdot(vd31_, g.vnorm(g.vsub(g.loc(dv), g.loc()))), m=vm31_)   # diver receding speed (cm/s), clamped to 1.1x max swim
        sp31_ = g.expr('min(v, 1.1 * m)', v=g.vlen(vd31_), m=vm31_)
        w31_ = g.expr('max(0.0, min(1.0, (r - 0.25 * m) / max(1.0, 0.25 * m)))', r=rc31_, m=vm31_)   # 0 below 25 % of max swim away, 1 from 50 %
        cm31_ = g.expr('a * (1.0 - h) * (1.0 - SB30) * (1.0 - w) * (1.0 - gr) * (1.0 - bb) * (1.0 - x)', a=atk_, h=hang_, w=aw_, gr=b2f(g, g.get('GrabOn')), bb=b2f(g, g.expr('(Now - BiteT0) < 1.8')), x=b2f(g, g.oget(dv, 'Dead', DCP)))
        ap31_ = b2f(g, g.expr('(Behaviour == 6) && (ApprMode != 2) && (AmbHold <= 1.0)'))
        need31_ = g.expr('c * w * max(1.15 * s, r + 150.0) + p * w * (r + 60.0)', c=cm31_, w=w31_, s=sp31_, r=rc31_, p=ap31_)
        fl31_ = g.expr('min(2.8, n / max(1.0, Speed))', n=need31_)
        on31_ = b2f(g, g.expr('n > 1.0', n=need31_))
        g.set('CloseT', g.expr('(c + Dt * (1.0 - 0.75 * o)) * w', c=g.get('CloseT'), o=on31_, w=b2f(g, g.expr('(d < 800.0) && (Behaviour == 1) && (Now >= AwayUntil)', d=dd_))))
        g.IF(g.expr('CloseT > (10.0 * DisengageK)'), lambda: (g.set('AwayUntil', g.expr('Now + 15.0')), g.set('CloseT', 0.0), g.set('NextRetarget', 0.0), g.IF(g.expr('!MegAI'), lambda: (g.set('Behaviour', 7), g.call(KS + ':PrintString', InString='[gwm31] orbit break-off -> retreat', bPrintToScreen=False, bPrintToLog=True))), g.set('AwayGoal', g.vadd(g.loc(dv), g.vmul(g.pure('/Script/Engine.Actor:GetActorForwardVector'), 10000.0)))))   # SPAWN36 DisengageK
        fl20_ = b2f(g, g.expr('Behaviour == 4')); kk20_ = b2f(g, g.expr('(Now - FleeT0) < 1.6')); ap20_ = b2f(g, g.expr('Behaviour == 6')); ro20_ = b2f(g, g.expr('Behaviour == 8'))
        tgt_ = g.expr('(1.0 - a) * (1.0 + f * (0.95 + 0.72 * PanicAmt + (0.65 + 0.35 * sm) * k) - p * 0.12 - r * 0.15) + a * (1.0 - h - b) * 1.0 + h * 0.3 + b * 1.45', a=atk_, h=hang_, b=burst_, f=fl20_, k=kk20_, sm=sm19_, p=ap20_, r=ro20_)
        ro26_ = b2f(g, g.expr('RiseOn && (Now >= AwayUntil)'))
        tgt_ = g.expr('t + r * ((2.6 + 0.18 * ja) - t)', t=tgt_, r=ro26_, ja=ja19_)
        sd26_ = g.expr('d - HalfLen * ScaleK', d=dd_)
        tgt_ = g.expr('t * (1.0 - c * (1.0 - max(0.4, min(1.0, (s - 200.0) / 400.0))))', t=tgt_, s=sd26_, c=b2f(g, g.expr('(AtkVar == 2) && (Behaviour == 1) && (Now >= AwayUntil)')))
        bk26_ = b2f(g, g.expr('(AtkVar != 2) && (Now - BiteT0 >= 0.0) && (Now - BiteT0 < 0.8)'))
        tgt_ = g.expr('t * (1.0 - 0.8 * c)', t=tgt_, c=bk26_)
        tgt_ = g.expr('t * (1.0 - 0.85 * p)', t=tgt_, p=b2f(g, g.expr('(AtkVar == 2) && ((Now - BiteT0) < 1.8)')))
        glide_ = g.expr('(1.0 - a) * (1.0 - f) * s', a=atk_, f=fl20_, s=g.expr('(1.0 - q) * b + q * max(0.0, min(1.0, (sin(Now * 0.33 + HalfLen) - 0.05) / 0.3))', b=b2f(g, g.expr('sin(Now * 0.33 + HalfLen) > 0.2')), q=g.oget(g.get('GM'), 'SwimV26', GCP)))
        tgt_ = g.expr('t * (1.0 + q * ((1.0 - a) * (1.0 - f) * (1.0 - p) * 0.12 - 0.27 * gl))', t=tgt_, q=g.oget(g.get('GM'), 'StalkV28', GCP), a=atk_, f=fl20_, p=ap20_, gl=glide_)
        tgt_ = g.expr('t * (1.0 + 0.3 * q * ip)', t=tgt_, q=g.oget(g.get('GM'), 'StalkV28', GCP), ip=b2f(g, g.expr('(Behaviour == 2) && (Now >= InspT) && (Now < InspT + 12.0)')))
        tgt_ = g.expr('t * (1.0 - 0.35 * u) * (1.0 + 0.15 * dp * a) * (1.0 - 0.55 * h)', t=tgt_, u=ut29_, dp=b2f(g, g.get('Desp')), a=atk_, h=b2f(g, g.expr('(q > 0.5) && (Behaviour == 6) && (AmbHold > 1.0)', q=g.oget(g.get('GM'), 'AiV29', GCP))))
        tgt_ = g.expr('t * (1.0 - SB30) + min(t, 0.55) * SB30', t=tgt_)
        tgt_ = g.expr('t * (1.0 - 0.12 * h + 0.35 * k + 0.25 * p)', t=tgt_, h=b2f(g, g.expr('MegAI && (Behaviour == 9)')), k=b2f(g, g.expr('MegAI && (Behaviour == 1) && (Now >= AwayUntil) && !GrabOn')), p=b2f(g, g.expr('MegAI && (Behaviour == 7) && (Now < AwayUntil)')))
        tgt_ = g.expr('max(t, f)', t=tgt_, f=fl31_)
        # R24 #05/#07: Smooth muscular lunge burst (2.15x base, capped 2.55x) + tight-tunnel speed moderation (L_CubaCaves) + smooth 0.55..0.90s inertia ramp (capped dSpdS/dt — ZERO warping!)
        gw43rng_ = g.expr('max(range, HalfLen * ScaleK * 2.2 * mg)', range=g.oget(g.get('GM'), 'GW43RangeCm', GCP), mg=mg19_)
        gw43gate_ = g.expr('(q > 0.5) && (Behaviour == 1) && (d < rng) && (Now >= AwayUntil) && !GrabOn && !Dead && LosOK && (Now - BiteT0 >= 1.8) && (AtkVar != 2) && (TunnelTight24 < 0.65)',
            q=g.oget(g.get('GM'), 'GWSpd43', GCP), d=dd_, rng=gw43rng_)
        gw43on_ = b2f(g, gw43gate_)
        bst_k19_ = g.expr('min(2.55, k * (0.86 * sm + 1.00 * lg + 0.05 * w + 0.10 * mg))', k=g.oget(g.get('GM'), 'GW43BurstK', GCP), sm=sm19_, lg=lg19_, w=b2f(g, g.get('IsWhite')), mg=mg19_)
        tgt_ = g.pure(KM + ':SelectFloat', A=g.expr('max(t, bk)', t=tgt_, bk=bst_k19_), B=tgt_, bPickA=gw43gate_)
        tgt_ = g.expr('t * (1.0 - 0.36 * TunnelTight24) * (1.0 - 0.35 * max(0.0, min(1.0, (AvoidStr - 0.35) / 0.65)))', t=tgt_)
        tgt_ = g.expr('t * (1.0 - 0.95 * w)', t=tgt_, w=b2f(g, g.get('GrabOn')))   # GRAB29: pinned to the diver in the hold
        spds_isp24_ = g.pure(KM + ':FClamp', Value=g.expr('1.6 + 0.75 * b + 0.85 * k * f + 0.70 * r + 1.2 * c + 0.70 * on + 0.85 * PanicAmt', b=burst_, k=kk20_, f=fl20_, r=ro26_, c=bk26_, on=gw43on_), Min=1.4, Max=2.8)
        spds_raw24_ = g.pure(KM + ':FInterpTo', Current=g.get('SpdS'), Target=tgt_, DeltaTime=g.get('Dt'), InterpSpeed=spds_isp24_)
        g.set('SpdS', g.pure(KM + ':FClamp', Value=spds_raw24_, Min=g.expr('SpdS - 1.65 * Dt'), Max=g.expr('SpdS + 1.45 * Dt')))
        g.IF(g.expr('Now >= LogSpdT'), lambda: (g.set('LogSpdT', g.expr('Now + 2.0')), g.call(KS + ':PrintString', InString=cat(g, '[speed] base ', g.pure(KStr + ':Conv_DoubleToString', InDouble=g.get('Speed')), ' cur ', g.pure(KStr + ':Conv_DoubleToString', InDouble=g.expr('Speed * SpdS')), ' beh ', g.pure(KStr + ':Conv_IntToString', InInt=g.get('Behaviour')), ' away ', g.pure(KStr + ':Conv_DoubleToString', InDouble=g.expr('AwayUntil - Now')), ' d ', g.pure(KStr + ':Conv_DoubleToString', InDouble=dd_), ' spds ', g.pure(KStr + ':Conv_DoubleToString', InDouble=g.get('SpdS')), ' need ', g.pure(KStr + ':Conv_DoubleToString', InDouble=need31_), ' rc ', g.pure(KStr + ':Conv_DoubleToString', InDouble=rc31_), ' rate ', g.pure(KStr + ':Conv_DoubleToString', InDouble=g.get('RateS'))), bPrintToScreen=False, bPrintToLog=True)))
        g.set('G35W', g.expr('w * min(1.0, max(0.0, q))', w=b2f(g, g.get('GrabOn')), q=g.oget(g.get('GM'), 'GwGrab35', GCP)))   # GWGRAB35: 2-3 heavy shakes instead of the 8.75 Hz buzz
        g.set('G35S', g.expr('(1.00 * sin(3.14159 * min(1.0, max(0.0, ((Now - GrabT0) - 0.05) / 0.70))) * sin(9.42478 * min(1.0, max(0.0, ((Now - GrabT0) - 0.05) / 0.70))) + 1.00 * sin(3.14159 * min(1.0, max(0.0, ((Now - GrabT0) - 1.15) / 0.70))) * sin(9.42478 * min(1.0, max(0.0, ((Now - GrabT0) - 1.15) / 0.70))) + 0.60 * sin(3.14159 * min(1.0, max(0.0, ((Now - GrabT0) - 2.05) / 0.40))) * sin(9.42478 * min(1.0, max(0.0, ((Now - GrabT0) - 2.05) / 0.40)))) * G35W')); g.set('G35S2', g.expr('(1.00 * sin(3.14159 * min(1.0, max(0.0, ((Now - GrabT0 - 0.06) - 0.05) / 0.70))) * sin(9.42478 * min(1.0, max(0.0, ((Now - GrabT0 - 0.06) - 0.05) / 0.70))) + 1.00 * sin(3.14159 * min(1.0, max(0.0, ((Now - GrabT0 - 0.06) - 1.15) / 0.70))) * sin(9.42478 * min(1.0, max(0.0, ((Now - GrabT0 - 0.06) - 1.15) / 0.70))) + 0.60 * sin(3.14159 * min(1.0, max(0.0, ((Now - GrabT0 - 0.06) - 2.05) / 0.40))) * sin(9.42478 * min(1.0, max(0.0, ((Now - GrabT0 - 0.06) - 2.05) / 0.40)))) * G35W')); g.set('G35S3', g.expr('(1.00 * sin(3.14159 * min(1.0, max(0.0, ((Now - GrabT0 - 0.10) - 0.05) / 0.70))) * sin(9.42478 * min(1.0, max(0.0, ((Now - GrabT0 - 0.10) - 0.05) / 0.70))) + 1.00 * sin(3.14159 * min(1.0, max(0.0, ((Now - GrabT0 - 0.10) - 1.15) / 0.70))) * sin(9.42478 * min(1.0, max(0.0, ((Now - GrabT0 - 0.10) - 1.15) / 0.70))) + 0.60 * sin(3.14159 * min(1.0, max(0.0, ((Now - GrabT0 - 0.10) - 2.05) / 0.40))) * sin(9.42478 * min(1.0, max(0.0, ((Now - GrabT0 - 0.10) - 2.05) / 0.40)))) * G35W'))
        tb_ = g.expr('Now - BiteT0'); th_ = g.expr('Now - HitT0')
        shk_ = g.expr('w * (1.0 - t / 0.7)', t=tb_, w=b2f(g, g.expr('t < 0.7', t=tb_)))
        shk_ = g.expr('max(s, 1.25 * w) * (1.0 - q35 * r35)', q35=g.pure(KM + ':FClamp', Value=g.oget(g.get('GM'), 'GwGrab35', GCP), Min=0.0, Max=1.0), r35=b2f(g, g.expr('(Now - GrabT0) < 3.3')), s=shk_, w=b2f(g, g.get('GrabOn')))
        thr_ = g.expr('w * (1.0 - t / 0.35)', t=th_, w=b2f(g, g.expr('t < 0.35', t=th_)))
        # R19: 9-var AnimBP Physics Contract (SpeedNorm, TurnRateNorm, TurnTightness, PitchCurv, BankDeg, ThrustEffort, FlinchAmt, AmbushState, AnimEnable)
        as19_ = g.pure(KM + ':SelectInt', A=4, B=g.pure(KM + ':SelectInt', A=3, B=g.pure(KM + ':SelectInt', A=2, B=g.pure(KM + ':SelectInt', A=1, B=0, bPickA=g.expr('(Behaviour == 2) || (Behaviour == 6) || (Behaviour == 9)')), bPickA=g.expr('(Behaviour == 1) && (Now >= AwayUntil) && ((gw > 0.5) || (bs > 0.5) || RiseOn)', gw=gw43on_, bs=burst_)), bPickA=g.expr('ja > 0.5', ja=ja19_)), bPickA=g.get('GrabOn'))
        g.set('AmbushState', as19_)
        tt_raw19_ = g.pure(KM + ':FClamp', Value=g.expr('abs(YawVel) * 2.0 * HalfLen * ScaleK / (57.3 * max(Speed * SpdS, 60.0))'), Min=0.0, Max=1.0)
        g.set('TurnTightness', g.pure(KM + ':FInterpTo', Current=g.get('TurnTightness'), Target=tt_raw19_, DeltaTime=g.get('Dt'), InterpSpeed=5.5))
        tr_raw19_ = g.pure(KM + ':FClamp', Value=g.expr('YawVel / max(YawRate, 1.0)'), Min=-1.0, Max=1.0)
        g.set('TurnRateNorm', g.pure(KM + ':FInterpTo', Current=g.get('TurnRateNorm'), Target=tr_raw19_, DeltaTime=g.get('Dt'), InterpSpeed=6.0))
        pc_raw19_ = g.pure(KM + ':FClamp', Value=g.expr('PitchVel / max(PitchRate, 1.0) + max(0.0 - 0.35, min(0.35, (t - c) / 40.0)) + 0.35 * ja', t=tp, c=cb['Pitch'], ja=ja19_), Min=-1.0, Max=1.0)
        g.set('PitchCurv', g.pure(KM + ':FInterpTo', Current=g.get('PitchCurv'), Target=pc_raw19_, DeltaTime=g.get('Dt'), InterpSpeed=5.5))
        # R24 #07: Physical acceleration-coupled propulsion (zero warp, tail sweeps always match forward thrust!)
        # Smooth look-attack multiplier SpdMulS24 (replaces old instant 1.38 step jump!)
        g.set('Straight34', g.expr('(Behaviour == 1) && (Now >= AwayUntil) && !Dead && !GrabOn && !DetOn && LosOK && (Now - FlinchT0 > 1.5) && (Now - BiteT0 > 1.8) && (Now - LungeT0 > 1.6) && (Now - UTurnT0 > 4.0) && (Now - AtkT0 >= 0.8) && !pd && (AvoidStr < 0.35) && (TunnelTight24 < 0.55) && (abs(AvoidPitch) < 0.25) && (Face34 >= 0.78)', pd=g.oget(dv, 'Dead', DCP)))
        g.set('TurnKeep35', g.expr('(k > 0.5) && Boost35 && (Behaviour == 1) && (Now >= AwayUntil) && !Dead && !GrabOn && !DetOn && LosOK && (Now - FlinchT0 > 1.5) && (Now - BiteT0 > 1.8) && (Now - LungeT0 > 1.6) && !pd && (AvoidStr < 0.35) && (TunnelTight24 < 0.55) && (Face34 >= 0.0)', k=g.oget(g.get('GM'), 'BoostThruTurn35', GCP), pd=g.oget(dv, 'Dead', DCP)))
        g.set('Boost35', False)
        blind75_ = g.expr('(Behaviour == 1) && (Now >= AwayUntil) && !Dead && !GrabOn && LosOK && (ViewDot < 0.20) && (Face34 >= 0.78) && (d < 1650.0) && (TunnelTight24 < 0.55) && !pd', d=dd_, pd=g.oget(dv, 'Dead', DCP))
        bst_on24_ = g.expr('((e > 0.5) && Seen34 && (SeenAcquire34 >= 0.08) && (s || TurnKeep35)) || bs', e=g.oget(g.get('GM'), 'LookAtkSpd34', GCP), s=g.get('Straight34'), bs=blind75_)
        g.IF(bst_on24_, lambda: g.set('Boost35', True))
        mul_tgt24_ = g.pure(KM + ':SelectFloat', A=1.20, B=1.0, bPickA=bst_on24_)
        g.set('SpdMulS24', g.pure(KM + ':FInterpTo', Current=g.get('SpdMulS24'), Target=mul_tgt24_, DeltaTime=g.get('Dt'), InterpSpeed=2.1))
        g.set('SpeedMul34', g.get('SpdMulS24'))
        g.set('SpeedBase34', g.expr('Speed * SpdS'))
        g.set('SpeedEffective34', g.expr('SpeedBase34 * SpeedMul34'))
        # Measure actual positive forward acceleration dSpeed/dt -> AccelNorm24 (0..1) directly powers SwimThrust & TailFreqHz!
        acc_raw24_ = g.pure(KM + ':FClamp', Value=g.expr('max(0.0, (SpeedEffective34 - PrevSpd24) / max(0.008, Dt)) / max(120.0, Speed * 1.05)'), Min=0.0, Max=1.0)
        g.set('AccelNorm24', g.pure(KM + ':FInterpTo', Current=g.get('AccelNorm24'), Target=acc_raw24_, DeltaTime=g.get('Dt'), InterpSpeed=7.0))
        g.set('PrevSpd24', g.get('SpeedEffective34'))
        sp_rat24_ = g.expr('SpeedEffective34 / max(Speed, 1.0)')
        sn_raw19_ = g.pure(KM + ':FClamp', Value=g.expr('r * 0.54', r=sp_rat24_), Min=0.0, Max=1.5)
        g.set('SpeedNorm', g.pure(KM + ':FInterpTo', Current=g.get('SpeedNorm'), Target=sn_raw19_, DeltaTime=g.get('Dt'), InterpSpeed=4.8))
        # R23+R31 (Bug 00298): Crisp brief hit-flinch & faster calm-down paired with r31_procedural_abps.py!
        fl_dur23_ = g.expr('0.24 + 0.42 * HitSeverity')
        flk_ = g.expr('w * max(0.0, 1.0 - t / max(0.20, d))', t=g.expr('Now - FlinchT0'), d=fl_dur23_, w=b2f(g, g.expr('(Now - FlinchT0) < d', d=fl_dur23_)))
        g.set('FlinchAmt', g.pure(KM + ':FClamp', Value=g.expr('FlinchSgn * max(0.15, min(1.0, FlinchAmp * (0.55 + 0.95 * HitSeverity))) * f', f=flk_), Min=-1.0, Max=1.0))
        g.IF(g.expr('(Now - HitT0) > (0.22 + 0.38 * HitSeverity)'), lambda: g.set('HitSeverity', g.pure(KM + ':FInterpTo', Current=g.get('HitSeverity'), Target=0.0, DeltaTime=g.get('Dt'), InterpSpeed=3.4)))
        pan_tgt23_ = g.pure(KM + ':SelectFloat', A=g.pure(KM + ':FClamp', Value=g.expr('1.0 - (Now - FleeT0) / 4.2'), Min=0.20, Max=1.0), B=0.0, bPickA=g.expr('Behaviour == 4'))
        g.set('PanicAmt', g.pure(KM + ':FInterpTo', Current=g.get('PanicAmt'), Target=pan_tgt23_, DeltaTime=g.get('Dt'), InterpSpeed=g.pure(KM + ':SelectFloat', A=1.15, B=1.50, bPickA=g.expr('Behaviour == 4'))))
        g55t_ = g.expr('on * g * (1.0 - G35W) * (1.0 - ja) * max(0.0, 1.0 - s - x - 0.8 * PanicAmt - AccelNorm24)', on=b2f(g, g.expr('q > 0.5', q=g.oget(g.get('GM'), 'Glide55', GCP))), ja=ja19_, s=shk_, x=thr_,
            g=g.expr('u * u * (3.0 - 2.0 * u)', u=g.pure(KM + ':FClamp', Value=g.expr('(TurnTightness - lo) / max(0.01, hi - lo)', lo=g.pure(KM + ':SelectFloat', A=g.oget(g.get('GM'), 'Gl55LoMeg', GCP), B=g.oget(g.get('GM'), 'Gl55Lo', GCP), bPickA=g.get('MegAI')), hi=g.pure(KM + ':SelectFloat', A=g.oget(g.get('GM'), 'Gl55HiMeg', GCP), B=g.oget(g.get('GM'), 'Gl55Hi', GCP), bPickA=g.get('MegAI'))), Min=0.0, Max=1.0)))
        g.set('Gl55', g.pure(KM + ':FInterpTo', Current=g.get('Gl55'), Target=g55t_, DeltaTime=g.get('Dt'), InterpSpeed=g.pure(KM + ':SelectFloat', A=g.oget(g.get('GM'), 'Gl55In', GCP), B=g.oget(g.get('GM'), 'Gl55Out', GCP), bPickA=g.expr('t > Gl55', t=g55t_))))
        te_tgt19_ = g.pure(KM + ':FClamp', Value=g.expr('(0.42 + 0.48 * (r - 0.85) + 0.52 * AccelNorm24 + 0.42 * PanicAmt + 0.30 * x - 0.32 * gl) * (1.0 - 0.48 * Gl55 * (1.0 - a))', r=sp_rat24_, x=thr_, gl=glide_, a=atk_), Min=0.0, Max=1.0)
        g.set('ThrustEffort', g.pure(KM + ':FInterpTo', Current=g.get('ThrustEffort'), Target=te_tgt19_, DeltaTime=g.get('Dt'), InterpSpeed=g.expr('4.2 + 3.0 * AccelNorm24 + 2.5 * PanicAmt')))
        g.set('Effort', g.get('ThrustEffort')); g.set('EffortEffective34', g.get('ThrustEffort'))
        # R24 SwimThrust (0..2) coupled STRICTLY to actual forward speed + positive dSpeed/dt acceleration + panic!
        sth_tgt23_ = g.pure(KM + ':FClamp', Value=g.expr('0.30 + 0.64 * r + 0.92 * AccelNorm24 + 0.58 * PanicAmt + 0.38 * gr - 0.20 * gl - 0.20 * Gl55 * (1.0 - a)', r=sp_rat24_, gr=b2f(g, g.get('GrabOn')), gl=glide_, a=atk_), Min=0.0, Max=2.0)
        g.set('SwimThrust', g.pure(KM + ':FInterpTo', Current=g.get('SwimThrust'), Target=sth_tgt23_, DeltaTime=g.get('Dt'), InterpSpeed=g.expr('5.5 + 3.5 * AccelNorm24 + 2.8 * PanicAmt')))
        # Physical stride tail-beat frequency (Hz) coupled to SpeedEffective34 + AccelNorm24!
        hz_tgt19_ = g.pure(KM + ':FClamp', Value=g.expr('(SpeedEffective34 / max(90.0, 1.32 * 2.0 * HalfLen * ScaleK)) * (0.90 + 0.22 * ThrustEffort + 0.48 * AccelNorm24 + 0.52 * PanicAmt) * (1.0 - 0.35 * Gl55 * (1.0 - a)) * (1.0 - 0.40 * gl) + 0.65 * s + 0.50 * x * (0.5 + HitSeverity) + 0.55 * abs(G35S)', a=atk_, gl=glide_, s=shk_, x=thr_), Min=0.18, Max=1.95)
        g.set('TailFreqHz', g.pure(KM + ':FInterpTo', Current=g.get('TailFreqHz'), Target=hz_tgt19_, DeltaTime=g.get('Dt'), InterpSpeed=g.expr('4.0 + 3.0 * AccelNorm24 + 2.5 * PanicAmt')))
        g.set('RateS', g.pure(KM + ':FClamp', Value=g.expr('TailFreqHz * 2.2'), Min=0.38, Max=3.6))
        osr32_ = g.expr('1.0 + OSk * (min(cap, max(1.0, RateS)) - 1.0)', cap=g.expr('1.8 * (1.0 - on) + max(1.8, min(3.8, c)) * on', on=gw43on_, c=g.oget(g.get('GM'), 'GW43ChargeRateCap', GCP)))
        g.IF(g.expr('(OneShotEnd > 0.0) && (Now < OneShotEnd) && (OSk > 0.0)'), lambda: g.set('OneShotEnd', g.expr('OneShotEnd - Dt * (o - 1.0)', o=osr32_)))
        g.IF(g.expr('(OneShotEnd > 0.0) && (Now >= OneShotEnd)'), lambda: (g.set('OneShotEnd', -100.0), g.set('OSk', 0.0), g.IF(g.pure(KS + ':IsValid', Object=g.oget(g.get('Species'), 'SkAnim', SDP)), lambda: g.call('/Script/Engine.SkeletalMeshComponent:PlayAnimation', self=g.get('Mesh'), NewAnimToPlay=g.oget(g.get('Species'), 'SkAnim', SDP), bLooping=True))))
        g.call('/Script/Engine.SkeletalMeshComponent:SetPlayRate', self=g.get('Mesh'), Rate=g.pure(KM + ':SelectFloat', A=osr32_, B=g.get('RateS'), bPickA=g.expr('Now < OneShotEnd')))
        g.IF(g.expr('G35W > 0.5'), lambda: g.set('BendS', g.expr('0.0 - 0.95 * G35S3')))
        # R19: BS20 X-axis = 0.0 in active hunt (ZERO double-bend with rebuilt 16-bone ABP_Spine54!), Y-axis = ThrustEffort!
        def bs20():
            try:
                ai20_ = g.pure('/Script/Engine.SkeletalMeshComponent:GetAnimInstance', self=g.get('Mesh'))
                c20_ = g.cast(ai20_['ReturnValue'], unreal.AnimSingleNodeInstance.static_class(), 'Actor', unreal.Actor)
                g.call('/Script/Engine.AnimSingleNodeInstance:SetBlendSpacePosition', self=g.castout(c20_), InPosition=g.vec(0.0, g.get('ThrustEffort'), 0.0))
                print('STEP20 BS20 BUILT (R19 X=0, Y=ThrustEffort)')
            except RuntimeError as e_:
                print('STEP20 BS20 SKIP (SetBlendSpacePosition not built):', e_)
        g.IF(g.get('BoneBend'), bs20)
        lift_ = g.expr('a * (1.0 - ja) * 20.0 * k', a=atk_, ja=ja19_, k=g.pure(KM + ':FClamp', Value=g.expr('1.0 - d / 550.0', d=dd_), Min=0.0, Max=1.0))   # R19: damp lift_ to 0 during vertical Jaws breach so +85 deg never over-tilts!
        oy_ = g.expr('18.0 * s * (1.0 - 0.75 * c2) * sin(Now * 55.0) + 1.5 * x * sin(Now * 31.0) + 2.5 * h * sin(Now * 2.1)', s=shk_, x=thr_, h=hang_, c2=b2f(g, g.expr('AtkVar == 2')))
        orl_ = g.expr('9.0 * s * sin(Now * 43.0) + 3.0 * x * sin(Now * 38.0)', s=shk_, x=thr_)
        g.call('/Script/Engine.SceneComponent:K2_SetRelativeRotation', self=g.get('Mesh'),
               NewRotation=g.pure(KM + ':ComposeRotators', A=g.pure(KM + ':MakeRotator', Roll=0.0, Pitch=0.0, Yaw=g.oget(g.get('Species'), 'MeshYaw', SDP)),
                                  B=g.pure(KM + ':MakeRotator', Roll=orl_, Pitch=lift_, Yaw=oy_)), bSweep=False, bTeleport=False)
        def g35mesh():
            a35_ = g.expr('13.0 * G35S'); mx35_ = g.brk(g.oget(g.get('Species'), 'MeshOffset', SDP))
            g.call('/Script/Engine.SceneComponent:K2_SetRelativeLocationAndRotation', self=g.get('Mesh'),
                   NewLocation=g.vec(g.expr('0.85 * HalfLen + (x - 0.85 * HalfLen) * cos(a * 0.0174533) - y * sin(a * 0.0174533)', x=mx35_['X'], y=mx35_['Y'], a=a35_), g.expr('(x - 0.85 * HalfLen) * sin(a * 0.0174533) + y * cos(a * 0.0174533)', x=mx35_['X'], y=mx35_['Y'], a=a35_), mx35_['Z']),
                   NewRotation=g.pure(KM + ':ComposeRotators', A=g.pure(KM + ':MakeRotator', Roll=0.0, Pitch=0.0, Yaw=g.oget(g.get('Species'), 'MeshYaw', SDP)),
                                      B=g.pure(KM + ':MakeRotator', Roll=g.expr('8.0 * G35S2'), Pitch=lift_, Yaw=a35_)), bSweep=False, bTeleport=False)
        g.IF(g.expr('G35W > 0.5'), g35mesh)
        # R18/R19/R40 (v1.0.10): Meg keeps mouth CLOSED (JawOpen=0.0, BiteLift=0.0) while cruising/stalking/idling — opens wide ONLY on close attack lunge, bite/grab, or DevTeeth!
        c2j_ = b2f(g, g.expr('AtkVar == 2')); c1j_ = b2f(g, g.expr('AtkVar == 1')); mgj_ = mg19_
        rb_ = b2f(g, g.expr('t < 2.5', t=tb_)); sw_ = b2f(g, g.expr('t < (0.7 + 0.6 * c)', t=tb_, c=c2j_))
        sw_ = g.expr('max(s, w) * (1.0 - q35 * r35)', q35=g.pure(KM + ':FClamp', Value=g.oget(g.get('GM'), 'GwGrab35', GCP), Min=0.0, Max=1.0), r35=b2f(g, g.expr('(Now - GrabT0) < 3.3')), s=sw_, w=b2f(g, g.get('GrabOn')))
        kj_ = g.expr('k3 + c1 * (k5 - k3) + c2 * (ks - k3)', c1=c1j_, c2=c2j_, k3=g.pure(KM + ':FClamp', Value=g.expr('1.0 - (d - h) / (3.0 * min(h, 380.0))', d=dd_, h=g.expr('max(60.0, HalfLen * ScaleK)')), Min=0.0, Max=1.0),
                     k5=g.pure(KM + ':FClamp', Value=g.expr('1.0 - (d - h) / (5.0 * h)', d=dd_, h=g.expr('max(60.0, HalfLen * ScaleK)')), Min=0.0, Max=1.0), ks=g.pure(KM + ':FClamp', Value=g.expr('1.0 - (d - h - 230.0) / 450.0', d=dd_, h=g.expr('max(60.0, HalfLen * ScaleK)')), Min=0.0, Max=1.0))
        fj31_ = g.pure(KM + ':FClamp', Value=g.expr('(f - 0.45) / 0.35', f=g.vdot(g.pure('/Script/Engine.Actor:GetActorForwardVector'), g.vnorm(g.vsub(g.loc(dv), g.loc())))), Min=0.0, Max=1.0)
        ap_ = g.expr('a * k * (1.0 - r) * f * (1.0 - w)', a=atk_, r=rb_, k=kj_, f=fj31_, w=b2f(g, g.expr('Now < AwayUntil')))
        jidle_ = g.expr('(1.0 - mg) * (0.04 * (0.5 + 0.5 * sin(Now * 0.6 + HalfLen)))', mg=mgj_)
        jaw_ = g.pure(KM + ':FClamp', Value=g.expr('max(max(ji, ja * b), p * (1.0 - w) + w * (0.5 + 0.5 * sin(Now * (26.0 - 11.0 * c))) + 0.3 * x)', ji=jidle_, ja=ja19_, b=b2f(g, g.expr('d < 1900.0', d=dd_)), p=ap_, w=sw_, x=thr_, c=c2j_), Min=0.0, Max=1.0)
        jaw_ = g.expr('j * (1.0 - G35W) + G35W * min(1.0, 0.18 + 0.12 * abs(G35S) + 0.62 * (max(0.0, 1.0 - abs(e - 0.86) / 0.16) + max(0.0, 1.0 - abs(e - 1.86) / 0.16)))', j=jaw_, e=g.expr('Now - GrabT0'))
        dt_teeth_ = g.oget(g.get('GM'), 'DevTeeth', GCP)
        jaw_ = g.pure(KM + ':SelectFloat', A=1.0, B=jaw_, bPickA=dt_teeth_)
        g.set('JawS', g.pure(KM + ':SelectFloat', A=1.0, B=g.pure(KM + ':FInterpTo', Current=g.get('JawS'), Target=jaw_, DeltaTime=g.get('Dt'), InterpSpeed=6.5), bPickA=dt_teeth_))
        jaw28(g, g.get('JawS'))
        g.call('/Script/Engine.SkeletalMeshComponent:SetMorphTarget', self=g.get('Mesh'), MorphTargetName='JawOpen', Value=g.get('JawS'), bRemoveZeroWeight=False)
        blift_ = g.pure(KM + ':SelectFloat', A=1.0, B=g.expr('(1.0 - mg) * JawS + mg * max(0.0, min(1.0, (JawS - 0.15) / 0.85))', mg=mgj_), bPickA=dt_teeth_)
        g.call('/Script/Engine.SkeletalMeshComponent:SetMorphTarget', self=g.get('Mesh'), MorphTargetName='BiteLift', Value=blift_, bRemoveZeroWeight=False)
        # SPEED34/FIX35: inserted after the jaw (JawS current), before the move. Baseline SpdS untouched.
        pc34 = g.pure(GS + ':GetPlayerController', PlayerIndex=0)
        vp34 = g.call('/Script/Engine.PlayerController:GetViewportSize', self=pc34)
        pp34 = g.pure(GS + ':ProjectWorldToScreen', Player=pc34, WorldPosition=g.loc(), bPlayerViewportRelative=False)
        rel34 = g.pure(GS + ':ProjectWorldToScreen', Player=pc34, WorldPosition=g.loc(), bPlayerViewportRelative=True)
        xy34 = g.pure(KM + ':BreakVector2D', InVec=pp34['ScreenPosition'])
        rr34 = g.pure(KM + ':BreakVector2D', InVec=rel34['ScreenPosition'])
        g.set('RectMinX34', g.expr('a - b', a=xy34['X'], b=rr34['X']))
        g.set('RectMinY34', g.expr('a - b', a=xy34['Y'], b=rr34['Y']))
        g.set('RectW34', g.expr('w - 2.0 * RectMinX34 - 2.0', w=vp34['SizeX']))
        g.set('RectH34', g.expr('h - 2.0 * RectMinY34 - 2.0', h=vp34['SizeY']))
        g.set('ScreenX34', rr34['X']); g.set('ScreenY34', rr34['Y'])
        nlocal34 = g.pure(GS + ':GetNumLocalPlayerControllers')
        rect34 = g.expr('(n == 1) && (RectMinX34 >= 0.0) && (RectMinY34 >= 0.0) && (RectW34 > 0.0) && (RectH34 > 0.0) && (ScreenX34 > 2.0) && (ScreenX34 < RectW34) && (ScreenY34 > 2.0) && (ScreenY34 < RectH34) && (ViewDot > 0.0)', n=nlocal34)
        inner34 = g.expr('(ScreenX34 > RectW34 * 0.03) && (ScreenX34 < RectW34 * 0.97) && (ScreenY34 > RectH34 * 0.03) && (ScreenY34 < RectH34 * 0.97)')
        g.set('Seen34', False)  # fail closed every tick; never reuse cached clear trace
        g.set('SeenInner34', False)
        def trace34():
            g.call(KA + ':Array_Clear', TargetArray=g.get('Ignore34'))
            g.call(KA + ':Array_Add', TargetArray=g.get('Ignore34'), NewItem=dv)
            tr34 = g.call(KS + ':LineTraceSingle', Start=g.get('CamLoc'), End=g.loc(), ActorsToIgnore=g.get('Ignore34'), TraceChannel='TraceTypeQuery1', bTraceComplex=True, DrawDebugType='None', bIgnoreSelf=True)
            g.IF(g.pure(KM + ':Not_PreBool', A=tr34['ReturnValue']), lambda: (g.set('Seen34', True), g.set('SeenInner34', inner34)))
        g.IF(g.pure(KM + ':BooleanAND', A=pp34['ReturnValue'], B=g.pure(KM + ':BooleanAND', A=rel34['ReturnValue'], B=rect34)), trace34)
        g.IF(g.get('SeenInner34'), lambda: g.set('SeenAcquire34', g.expr('min(0.08, SeenAcquire34 + Dt)')), lambda: g.IF(g.expr('!Seen34'), lambda: g.set('SeenAcquire34', 0.0)))
        # FIX35 gate. Face34 = heading . diver (attacking the diver: 0.8 = the line-up that fully opens the jaw, GWM31 fj31_).
        # Aim35 = heading . current Goal (straight on its OWN attack line: AI30 aims at a side-entry point up to 4.5 m beside the diver,
        # so the old 'heading . diver >= 0.995' could only pass in the last ~2 HL of a charge). Curvature <= 0.8 v/BL, pitch error <= 10 deg,
        # terrain avoidance below the AV30 hard-terrain level (0.4). Mouth = max(JawS, jaw_): jaw_ is the JawOpen morph actually drawn this
        # tick; JawS is its 5/s-smoothed BiteLift copy (~0.2 s / ~1 m late on a charge). Read AFTER this tick's steering/rotation/jaw.
        g.set('Face34', g.vdot(g.pure('/Script/Engine.Actor:GetActorForwardVector'), g.vnorm(g.vsub(g.loc(dv), g.loc()))))
        g.set('Aim35', g.vdot(g.pure('/Script/Engine.Actor:GetActorForwardVector'), g.vnorm(g.vsub(g.get('Goal'), g.loc()))))
        def enh_sh9_tick():
            g.IF(g.expr('e && bs && (Now >= SubThumpCD75)', e=g.oget(g.get('GM'), 'EnhOn', GCP), bs=blind75_), lambda: (g.play_at(SND('WaterThrash'), g.loc(), 0.42), g.set('SubThumpCD75', g.expr('Now + 8.5'))))
            g.IF(g.expr('e && (Behaviour == 1) && (Now >= AwayUntil) && !Dead', e=g.oget(g.get('GM'), 'EnhOn', GCP)), lambda: (g.oset(g.get('GM'), 'StrikeLoc75', g.loc(), GCP), g.oset(g.get('GM'), 'StrikeTime75', g.get('Now'), GCP)))
            g.IF(g.expr('e && !Dead && (Now < WoundBloodUntil75) && (Now >= WoundBloodNext75)', e=g.oget(g.get('GM'), 'EnhOn', GCP)), lambda: (blood(g, g.loc(), 0.32), g.set('WoundBloodNext75', g.expr('Now + 1.35'))))
        g.IF(g.pure(KS + ':IsValid', Object=g.get('GM')), enh_sh9_tick)
        fwd = g.pure('/Script/Engine.Actor:GetActorForwardVector')
        # R19 Jaws Poster ~1.0s Pre-Impact Camera Focus Trigger: locks diver gaze downward onto rising wide-open jaws right before impact!
        def jaws_cam19():
            eta19_ = g.expr('max(0.0, (d - HalfLen * ScaleK) / max(SpeedEffective34, 450.0))', d=dd_)
            def fire_jcam19():
                g.set('JawsCamFired', True)
                g.oset(dv, 'JawsFocus', True, DCP)
                g.oset(dv, 'JawsFocusShark', g.pure('/Script/Engine.ActorComponent:GetOwner', self=g.pure('/Script/Engine.Actor:K2_GetRootComponent')), DCP)
                g.oset(dv, 'JawsFocusT0', g.get('Now'), DCP)
                g.play_at(SND('WaterThrash'), g.loc(), 0.58)
                g.play_at(SND('pl_heart_beat_fast'), g.loc(dv), 0.90)
                g.call(KS + ':PrintString', InString=cat(g, '[jaws19] camera focus LOCKED eta=', S20(eta19_), ' d=', S20(dd_), ' pitch=', S20(np_)), bPrintToScreen=False, bPrintToLog=True)
            g.IF(g.expr('!JawsCamFired && (eta <= 1.15) && (d < 1350.0) && (p >= 42.0)', eta=eta19_, d=dd_, p=np_), fire_jcam19)
            g.IF(g.get('JawsCamFired'), lambda: g.oset(dv, 'JawsFocusHead', g.vadd(g.loc(), g.vmul(fwd, g.expr('0.85 * HalfLen * ScaleK'))), DCP))
        g.IF(g.expr('(ja > 0.5) && !pd', ja=ja19_, pd=g.oget(dv, 'Dead', DCP)), jaws_cam19)
        # R24 #05/#06: HARD 15-FOOT (460 cm) CUSHION & TANGENTIAL GLIDE — cancels inward velocity inside 460 cm so shark faces NEVER stick in walls!
        mvd_ = g.vmul(fwd, g.expr('SpeedEffective34 * Dt'))
        sst_ = g.loc()
        swp_len24_ = g.expr('max(460.0, SpeedEffective34 * Dt + HalfLen * ScaleK + 220.0)')
        sen_ = g.vadd(sst_, g.vmul(fwd, swp_len24_))
        swp_ = g.call(KS + ':SphereTraceSingle', Start=sst_, End=sen_, Radius=g.expr('max(42.0, 0.72 * b * ScaleK)', b=g.brk(g.pure('/Script/Engine.BoxComponent:GetUnscaledBoxExtent', self=g.get('Body')))['Y']), TraceChannel='TraceTypeQuery1', bTraceComplex=True, DrawDebugType='None', bIgnoreSelf=True)
        shb_ = g.pure(GS + ':BreakHitResult', Hit=swp_['OutHit'])
        sblk_raw27_ = g.pure(KM + ':BooleanAND', A=swp_['ReturnValue'], B=g.pure(KM + ':Not_PreBool', A=g.pure(KM + ':EqualEqual_ObjectObject', A=shb_['HitActor'], B=dv)))
        # R27 #11: During active floor attack (FloorAtk27 > 0.5), let shark swoop down to 160 cm before tangential floor slide while keeping full 460 cm horizontal wall cushion!
        is_fl_hit27_ = g.expr('(FloorAtk27 > 0.5) && (nz > 0.65) && (hd > 160.0)', nz=g.brk(shb_['Normal'])['Z'], hd=g.vdist(sst_, shb_['Location']))
        sblk_ = g.pure(KM + ':BooleanAND', A=sblk_raw27_, B=g.pure(KM + ':Not_PreBool', A=is_fl_hit27_))
        g.set('MoveBlocked34', sblk_)
        def slide_():
            sn_ = shb_['Normal']
            hd24_ = g.vdist(sst_, shb_['Location'])
            ck24_ = g.pure(KM + ':FClamp', Value=g.expr('(460.0 - d) / 260.0', d=hd24_), Min=0.0, Max=1.0)
            in_dot_ = g.pure(KM + ':FMin', A=g.vdot(mvd_, sn_), B=0.0)
            sl_ = g.vsub(mvd_, g.vmul(sn_, g.expr('d * (0.65 + 0.35 * k)', d=in_dot_, k=ck24_)))
            g.call('/Script/Engine.Actor:K2_AddActorWorldOffset', DeltaLocation=g.vadd(sl_, g.vmul(sn_, g.expr('(45.0 + 95.0 * k) * Dt', k=ck24_))), bSweep=False, bTeleport=False)
            g.set('AvoidStr', g.pure(KM + ':FMax', A=g.get('AvoidStr'), B=g.expr('0.65 + 0.35 * k', k=ck24_)))
        g.IF(sblk_, slide_, lambda: g.call('/Script/Engine.Actor:K2_AddActorWorldOffset', DeltaLocation=mvd_, bSweep=False, bTeleport=False))
        g.IF(g.expr('v > 1.0', v=g.pure(KM + ':VSize', A=g.get('WAvoidPush32'))), lambda: g.call('/Script/Engine.Actor:K2_AddActorWorldOffset', DeltaLocation=g.vmul(g.get('WAvoidPush32'), g.get('Dt')), bSweep=False, bTeleport=False))
        # stay under the surface (R19 Jaws breach rises up to -35 cm right under surface diver; normal cruise clamps -100 cm)
        lb2 = g.brk(g.loc())
        wz = g.oget(g.get('GM'), 'WaterSurfaceZ', GCP)
        surf_cap19_ = g.expr('w - 100.0 + 65.0 * ja', w=wz, ja=ja19_)
        g.IF(g.expr('z > sc', z=lb2['Z'], sc=surf_cap19_), lambda: g.call('/Script/Engine.Actor:K2_SetActorLocation', NewLocation=g.vec(lb2['X'], lb2['Y'], surf_cap19_), bSweep=False, bTeleport=False))
        # S28e per-tick seabed clearance (bug fix): short trace down from the body centre; if the ground is closer than the clearance, ease the shark up (up to ~4x the gap per s, min 80 cm/s).
        # clearance = max(1.2 m, 0.45 half-length), but never more than the diver's own height over that ground (+0.4 m) so bites/rises still reach a diver near the bed,
        # and never more than half the water column in very shallow water (stays mid-water instead of pinning to the surface). Diver hits are ignored.
        lb3 = g.brk(g.loc())
        gtr28 = g.call(KS + ':LineTraceSingle', Start=g.vec(lb3['X'], lb3['Y'], g.expr('min(z + 250.0, w - 5.0)', z=lb3['Z'], w=wz)), End=g.vsub(g.loc(), g.vec(0.0, 0.0, 450.0)), TraceChannel='TraceTypeQuery1', bTraceComplex=True, DrawDebugType='None', bIgnoreSelf=True)
        gth28 = g.pure(GS + ':BreakHitResult', Hit=gtr28['OutHit'])
        gz28_ = g.brk(gth28['Location'])['Z']
        gok28_ = g.pure(KM + ':BooleanAND', A=gtr28['ReturnValue'], B=g.pure(KM + ':Not_PreBool', A=g.pure(KM + ':EqualEqual_ObjectObject', A=gth28['HitActor'], B=dv)))
        gcl28_base_ = g.expr('max(50.0, min(max(120.0, 0.45 * HalfLen * ScaleK), min(max(60.0, dz - h + 40.0), 0.5 * (w - 100.0 - h))))', dz=g.brk(g.loc(dv))['Z'], h=gz28_, w=wz)
        gcl28_ = g.pure(KM + ':SelectFloat', A=65.0, B=gcl28_base_, bPickA=g.expr('FloorAtk27 > 0.5'))
        # S28f: ground within 60 cm of the surface clamp (beach shelf / reef top) -> no room to lift: back out horizontally toward the diver (>= 1.5 m/s) and re-aim there.
        #       ground above the centre with water to spare = arch / overhang / wreck deck above -> left to the sweep (no lift through it).
        sx28_ = g.brk(g.vnorm(g.vec(g.expr('a - b', a=g.brk(g.loc(dv))['X'], b=lb3['X']), g.expr('a - b', a=g.brk(g.loc(dv))['Y'], b=lb3['Y']), 0.0)))
        g.IF(g.pure(KM + ':BooleanAND', A=gok28_, B=g.expr('(w - 100.0 - h) < 60.0', h=gz28_, w=wz)),
             lambda: (g.call('/Script/Engine.Actor:K2_AddActorWorldOffset', DeltaLocation=g.vec(g.expr('x * max(150.0, Speed * SpdS) * Dt', x=sx28_['X']), g.expr('y * max(150.0, Speed * SpdS) * Dt', y=sx28_['Y']), 0.0), bSweep=False, bTeleport=False),
                      g.IF(g.expr('Behaviour == 2'), lambda: g.set('Goal', g.loc(dv)))),
             lambda: g.IF(g.pure(KM + ':BooleanAND', A=gok28_, B=g.expr('(z < h + c) && (h <= z)', z=lb3['Z'], h=gz28_, c=gcl28_)),
                          lambda: g.call('/Script/Engine.Actor:K2_AddActorWorldOffset', DeltaLocation=g.vec(0.0, 0.0, g.expr('max(0.0, min(min(h + c - z, w - 100.0 - z), min(240.0, 3.5 * (h + c - z)) * Dt))', h=gz28_, c=gcl28_, z=lb3['Z'], w=wz)), bSweep=False, bTeleport=False)))
        # R35 (#08 AjantaTemple + ALL 16 maps): Hardened shark stuck detector & open-water pocket escape!
        def stuck_chk35():
            sl35_ = g.loc()
            md35_ = g.vdist(sl35_, g.get('StuckRefLoc35'))
            def on_stuck35():
                g.set('StuckCnt35', g.expr('StuckCnt35 + 1'))
                g.set('StuckBestD35', 0.0)
                g.set('StuckEscGoal35', g.get('Home'))
                sb35_ = g.brk(sl35_)
                wz35_ = g.oget(g.get('GM'), 'WaterSurfaceZ', GCP)
                dz35_ = g.pure(KM + ':SelectFloat', A=-280.0, B=-80.0, bPickA=g.expr('q_z > (q_w - 550.0)', q_z=sb35_['Z'], q_w=wz35_))
                rad35_ = g.expr('max(55.0, min(110.0, 0.35 * HalfLen * ScaleK))')
                def ray35(ri):
                    ang35_ = g.expr('q_i * 0.78539816', q_i=ri)
                    dx35_ = g.pure(KM + ':Cos', A=ang35_)
                    dy35_ = g.pure(KM + ':Sin', A=ang35_)
                    ep35_ = g.vec(g.expr('q_x + q_dx * 1800.0', q_x=sb35_['X'], q_dx=dx35_),
                                  g.expr('q_y + q_dy * 1800.0', q_y=sb35_['Y'], q_dy=dy35_),
                                  g.pure(KM + ':FMin', A=g.expr('q_z + q_dz', q_z=sb35_['Z'], q_dz=dz35_), B=g.expr('q_w - 180.0', q_w=wz35_)))
                    tr35_ = g.call(KS + ':SphereTraceSingle', Start=sl35_, End=ep35_, Radius=rad35_, TraceChannel='TraceTypeQuery1', bTraceComplex=True, DrawDebugType='None', bIgnoreSelf=True)
                    hb35_ = g.pure(GS + ':BreakHitResult', Hit=tr35_['OutHit'])
                    hit35_ = g.pure(KM + ':BooleanAND', A=tr35_['ReturnValue'], B=g.pure(KM + ':Not_PreBool', A=g.pure(KM + ':EqualEqual_ObjectObject', A=hb35_['HitActor'], B=dv)))
                    cd35_ = g.pure(KM + ':SelectFloat', A=g.vdist(sl35_, hb35_['Location']), B=1800.0, bPickA=hit35_)
                    cp35_ = g.pure(KM + ':SelectVector', A=g.vadd(sl35_, g.vmul(g.vnorm(g.vsub(ep35_, sl35_)), g.expr('max(0.0, q_d - 160.0)', q_d=cd35_))), B=ep35_, bPickA=hit35_)
                    g.IF(g.expr('q_d > StuckBestD35', q_d=cd35_), lambda: (g.set('StuckBestD35', cd35_), g.set('StuckEscGoal35', cp35_)))
                g.FOR(0, 7, ray35)
                g.set('Goal', g.get('StuckEscGoal35')); g.set('AwayGoal', g.get('StuckEscGoal35'))
                g.set('Behaviour', 7); g.set('AwayUntil', g.expr('Now + 4.5')); g.set('NextRetarget', g.expr('Now + 3.2'))
                g.set('StuckEscUntil35', g.expr('Now + 3.5')); g.set('AvoidStr', 0.0); g.set('UTurnT0', -100.0); g.set('YawVel', 0.0)
                tr_dn35_ = g.call(KS + ':LineTraceSingle', Start=sl35_, End=g.vsub(sl35_, g.vec(0.0, 0.0, 420.0)), TraceChannel='TraceTypeQuery1', bTraceComplex=True, DrawDebugType='None', bIgnoreSelf=True)
                g.IF(g.expr('(q_z > (q_w - 420.0)) && !q_hit', q_z=sb35_['Z'], q_w=wz35_, q_hit=tr_dn35_['ReturnValue']),
                     lambda: g.call('/Script/Engine.Actor:K2_AddActorWorldOffset', DeltaLocation=g.vec(0.0, 0.0, -140.0), bSweep=False, bTeleport=False))
                def hard_unstuck35():
                    edir35_ = g.vnorm(g.vsub(g.get('StuckEscGoal35'), sl35_))
                    step35_ = g.pure(KM + ':FClamp', Value=g.expr('StuckBestD35 - 180.0'), Min=260.0, Max=900.0)
                    np35_ = g.pure(KM + ':SelectVector', A=g.vadd(sl35_, g.vmul(edir35_, step35_)), B=g.get('Home'), bPickA=g.expr('StuckBestD35 >= 420.0'))
                    npb35_ = g.brk(np35_)
                    nloc35_ = g.vec(npb35_['X'], npb35_['Y'], g.pure(KM + ':FMin', A=npb35_['Z'], B=g.expr('q_w - 180.0', q_w=wz35_)))
                    g.call('/Script/Engine.Actor:K2_SetActorLocation', NewLocation=nloc35_, bSweep=False, bTeleport=True)
                    er35_ = g.pure(KM + ':BreakRotator', InRot=g.pure(KM + ':Conv_VectorToRotator', InVec=g.vsub(g.get('StuckEscGoal35'), nloc35_)))
                    g.call('/Script/Engine.Actor:K2_SetActorRotation', NewRotation=g.pure(KM + ':MakeRotator', Roll=0.0, Pitch=g.pure(KM + ':FClamp', Value=er35_['Pitch'], Min=-25.0, Max=15.0), Yaw=er35_['Yaw']), bTeleportPhysics=True)
                    g.set('StuckCnt35', 0)
                    g.call(KS + ':PrintString', InString=cat(g, '[stuck35] hard escape bestD=', S20(g.get('StuckBestD35'))), bPrintToScreen=False, bPrintToLog=True)
                g.IF(g.expr('StuckCnt35 >= 2'), hard_unstuck35,
                     lambda: g.call(KS + ':PrintString', InString=cat(g, '[stuck35] soft escape bestD=', S20(g.get('StuckBestD35'))), bPrintToScreen=False, bPrintToLog=True))
            g.IF(g.expr('q_md < 120.0', q_md=md35_), on_stuck35, lambda: g.set('StuckCnt35', 0))
            g.set('StuckRefLoc35', g.loc()); g.set('StuckRefT35', g.get('Now'))
        g.IF(g.expr('!GrabOn && (Now - StuckRefT35 >= 2.5)'), stuck_chk35)
        # GRAB29 (gate GM GrabV29, default 0): White/Meg contact bite -> 2.5 s grab-and-hold: mouth pinned at contact distance (outside the PM28 col
        # body band, camera never inside the head), 20 x BiteMult at t = 0 / 1 / 2 s with big blood, then the normal HC29 swim-away. Spear breaks it.
        def away29():   # unchanged HC29 post-bite state + swim-away (was inline in dobite)
            g.set('BiteCD', g.expr('Now + 6.0')); g.oset(g.get('GM'), 'LastBiteAt', g.get('Now'), GCP); g.set('NextDecide', g.expr('Now + 15.0')); g.set('BiteT0', g.get('Now')); g.set('AwayUntil', g.expr('Now + 20.0')); g.set('Behaviour', 7); g.set('NextRetarget', 0.0); fb_ = g.brk(g.pure('/Script/Engine.Actor:GetActorForwardVector')); g.set('AwayGoal', g.vadd(g.loc(dv), g.vec(g.expr('x * 10000.0', x=fb_['X']), g.expr('y * 10000.0', y=fb_['Y']), 0.0)))
            g.play_at(SND('WaterThrash'), g.loc(), 0.45)
            g.IF(g.expr('(Now - LungeT0) < 6.0'), lambda: (clip21('A21_Bite', 1.0), g.call(KS + ':PrintString', InString='[a21] lunge bite', bPrintToScreen=False, bPrintToLog=True)))   # A21 t71u
            fb26_ = g.brk(g.pure('/Script/Engine.Actor:GetActorForwardVector'))
            g.IF(g.expr('AtkVar == 2'), lambda: g.set('AwayGoal', g.vadd(g.loc(), g.vec(g.expr('0.0 - x * 3000.0 - y * ApprSide * 6000.0', x=fb26_['X'], y=fb26_['Y']), g.expr('0.0 - y * 3000.0 + x * ApprSide * 6000.0', x=fb26_['X'], y=fb26_['Y']), -300.0))))   # S26 camera chomp: turn away, not through the camera
            sg26_ = g.expr('2.0 * b - 1.0', b=b2f(g, g.expr('ApprSide >= 0.0')))
            g.IF(g.expr('AtkVar != 2'), lambda: g.set('AwayGoal', g.vadd(g.loc(), g.vec(g.expr('x * 5000.0 - y * s * 6000.0', x=fb26_['X'], y=fb26_['Y'], s=sg26_), g.expr('y * 5000.0 + x * s * 6000.0', x=fb26_['X'], y=fb26_['Y'], s=sg26_), -300.0))))   # S26 fix: veer off to the side
            g.IF(g.get('MegAI'), megpeel30)   # MEG30
        def hit29():   # R31 Grab Damage: Easy = 14.0 + 9.8 + 9.8 = 33.6 (3 full grabs to die); Med/Hard = 20.0 + 15.0 + 15.0 = 50.0 (50% max HP); counterattacking early takes only chomp 1 (~40%)!
            g.set('GrabHits', g.expr('GrabHits + 1.0'))
            ez31_ = g.expr('d < 0.5', d=g.oget(g.get('GM'), 'Difficulty', GCP))
            ch1_31_ = g.expr('GrabHits < 1.5')
            cdmg_ez31_ = g.pure(KM + ':SelectFloat', A=14.0, B=9.8, bPickA=ch1_31_)
            cdmg_mh31_ = g.pure(KM + ':SelectFloat', A=20.0, B=15.0, bPickA=ch1_31_)
            cdmg19_ = g.pure(KM + ':SelectFloat', A=cdmg_ez31_, B=cdmg_mh31_, bPickA=ez31_)
            g.call(DCP + ':ApplyBite', self=dv, Dmg=cdmg19_)
            blood(g, g.vadd(g.loc(dv), g.vmul(g.vnorm(g.vsub(g.loc(), g.loc(dv))), 60.0)), 1.7)
            g.set('BiteT0', g.get('Now')); g.oset(dv, 'GrabHitT', g.get('Now'), DCP)
            g.play_at(SND('pl_heart_beat_fast'), g.loc(dv))
            g.call(KS + ':PrintString', InString=cat(g, '[grab29] hit ', g.pure(KStr + ':Conv_DoubleToString', InDouble=g.get('GrabHits')), ' dmg ', g.pure(KStr + ':Conv_DoubleToString', InDouble=cdmg19_), ' hp ', g.pure(KStr + ':Conv_DoubleToString', InDouble=g.oget(dv, 'Health', DCP))), bPrintToScreen=False, bPrintToLog=True)
        def rel29():   # end of the hold (2.5 s or diver dead) -> the normal HC29 swim-away; 12 s spacing counts from the release
            g.set('GrabOn', False); g.oset(dv, 'Grabbed', False, DCP)
            g.call(KS + ':PrintString', InString=cat(g, '[grab29] release hits ', g.pure(KStr + ':Conv_DoubleToString', InDouble=g.get('GrabHits')), ' hold ', g.pure(KStr + ':Conv_DoubleToString', InDouble=g.expr('Now - GrabT0'))), bPrintToScreen=False, bPrintToLog=True)
            away29()
        def grab29t():
            # R27 #09: Trace seabed every tick during grab/thrash & clamp BOTH diver Z and shark Z strictly >= seabed + 140 cm (and <= WaterSurfaceZ - 80 cm)!
            wz_g27 = g.oget(g.get('GM'), 'WaterSurfaceZ', GCP)
            zmax_g27 = g.expr('w - 80.0', w=wz_g27)
            dvl_g27 = g.brk(g.loc(dv))
            tr_dg27 = g.call(KS + ':LineTraceSingle', Start=g.vec(dvl_g27['X'], dvl_g27['Y'], g.expr('z + 350.0', z=dvl_g27['Z'])), End=g.vec(dvl_g27['X'], dvl_g27['Y'], g.expr('z - 3000.0', z=dvl_g27['Z'])), TraceChannel='TraceTypeQuery1', bTraceComplex=True, DrawDebugType='None', bIgnoreSelf=True)
            hb_dg27 = g.pure(GS + ':BreakHitResult', Hit=tr_dg27['OutHit'])
            dg_ok27 = g.pure(KM + ':BooleanAND', A=tr_dg27['ReturnValue'], B=g.pure(KM + ':Not_PreBool', A=g.pure(KM + ':EqualEqual_ObjectObject', A=hb_dg27['HitActor'], B=dv)))
            dv_minz27 = g.pure(KM + ':SelectFloat', A=g.expr('min(zm, f + 140.0)', zm=zmax_g27, f=g.brk(hb_dg27['Location'])['Z']), B=g.expr('z - 5000.0', z=dvl_g27['Z']), bPickA=dg_ok27)
            dv_clz27 = g.pure(KM + ':FClamp', Value=dvl_g27['Z'], Min=dv_minz27, Max=zmax_g27)
            g.IF(g.expr('abs(a - b) > 1.0', a=dv_clz27, b=dvl_g27['Z']), lambda: g.call('/Script/Engine.Actor:K2_SetActorLocation', self=dv, NewLocation=g.vec(dvl_g27['X'], dvl_g27['Y'], dv_clz27), bSweep=False, bTeleport=False))
            # Clamp shark pitch to [-22, +22] deg during grab so Meg tail never plunges underground!
            gr_rot27 = g.pure(KM + ':BreakRotator', InRot=g.pure('/Script/Engine.Actor:K2_GetActorRotation'))
            g.IF(g.expr('abs(p) > 22.0', p=gr_rot27['Pitch']), lambda: g.call('/Script/Engine.Actor:K2_SetActorRotation', NewRotation=g.pure(KM + ':MakeRotator', Roll=gr_rot27['Roll'], Pitch=g.pure(KM + ':FClamp', Value=gr_rot27['Pitch'], Min=-22.0, Max=22.0), Yaw=gr_rot27['Yaw']), bTeleportPhysics=False))
            fw29g = g.pure('/Script/Engine.Actor:GetActorForwardVector')
            be29g = g.brk(g.pure('/Script/Engine.BoxComponent:GetUnscaledBoxExtent', self=g.get('Body')))
            g29_raw_ = g.vsub(g.loc(dv), g.vmul(fw29g, g.expr('0.85 * HalfLen * ScaleK + 48.0 + 0.55 * b * ScaleK', b=be29g['Y'])))
            g29_rb_ = g.brk(g29_raw_)
            tr_sg27 = g.call(KS + ':LineTraceSingle', Start=g.vec(g29_rb_['X'], g29_rb_['Y'], g.expr('z + 450.0', z=g29_rb_['Z'])), End=g.vec(g29_rb_['X'], g29_rb_['Y'], g.expr('z - 3000.0', z=g29_rb_['Z'])), TraceChannel='TraceTypeQuery1', bTraceComplex=True, DrawDebugType='None', bIgnoreSelf=True)
            hb_sg27 = g.pure(GS + ':BreakHitResult', Hit=tr_sg27['OutHit'])
            sg_ok27 = g.pure(KM + ':BooleanAND', A=tr_sg27['ReturnValue'], B=g.pure(KM + ':Not_PreBool', A=g.pure(KM + ':EqualEqual_ObjectObject', A=hb_sg27['HitActor'], B=dv)))
            sh_minz27 = g.pure(KM + ':SelectFloat', A=g.expr('min(zm, f + 140.0)', zm=zmax_g27, f=g.brk(hb_sg27['Location'])['Z']), B=g.expr('z - 5000.0', z=g29_rb_['Z']), bPickA=sg_ok27)
            g29_tgt_ = g.vec(g29_rb_['X'], g29_rb_['Y'], g.pure(KM + ':FClamp', Value=g29_rb_['Z'], Min=sh_minz27, Max=zmax_g27))
            g29_step_ = g.brk(g.pure(KM + ':VInterpTo', Current=g.loc(), Target=g29_tgt_, DeltaTime=g.get('Dt'), InterpSpeed=10.5))
            g.call('/Script/Engine.Actor:K2_SetActorLocation', NewLocation=g.vec(g29_step_['X'], g29_step_['Y'], g.pure(KM + ':FClamp', Value=g29_step_['Z'], Min=sh_minz27, Max=zmax_g27)), bSweep=False, bTeleport=False)
            g.oset(dv, 'G30Head', g.vadd(g.loc(), g.vmul(fw29g, g.expr('0.85 * HalfLen * ScaleK'))), DCP); g.oset(dv, 'G30F', fw29g, DCP)   # GRAB30 camera pose
            g.oset(dv, 'G30R', g.pure('/Script/Engine.Actor:GetActorRightVector'), DCP); g.oset(dv, 'G30U', g.pure('/Script/Engine.Actor:GetActorUpVector'), DCP); g.oset(dv, 'G30HL', g.expr('HalfLen * ScaleK'), DCP)   # mouth zone touching the capsule (BiteGap -6)
            el29_ = g.expr('Now - GrabT0')
            def bub35(n35):   # GWGRAB35: bubble burst out of the mouth / gills
                def f35():
                    g.set('GBub35', g.expr('GBub35 + 1.0')); fw35_ = g.pure('/Script/Engine.Actor:GetActorForwardVector')
                    def one35(i35):
                        lc35_ = g.brk(g.vadd(g.vadd(g.loc(), g.vmul(fw35_, g.expr('(0.55 + 0.35 * r) * HalfLen * ScaleK', r=g.pure(KM + ':RandomFloat')))), g.vmul(g.pure(KM + ':RandomUnitVector'), g.expr('(25.0 + 45.0 * r) * ScaleK', r=g.pure(KM + ':RandomFloat')))))   # ART35 fix2: spawn point clamped to >= 60 cm below the water surface
                        tr35_ = g.pure(KM + ':MakeTransform', Location=g.vec(lc35_['X'], lc35_['Y'], g.expr('min(z, w - 60.0)', z=lc35_['Z'], w=g.oget(g.get('GM'), 'WaterSurfaceZ', GCP))), Scale=g.vec(1, 1, 1))
                        b35_ = g.call(GS + ':BeginDeferredActorSpawnFromClass', ActorClass=g.oget(g.get('GM'), 'G35BubCls', GCP), SpawnTransform=tr35_, CollisionHandlingOverride='AlwaysSpawn')
                        g.call(GS + ':FinishSpawningActor', Actor=b35_['ReturnValue'], SpawnTransform=tr35_)
                        g.call(KA + ':Array_Add', TargetArray=g.get('G35Bubs'), NewItem=b35_['ReturnValue'])   # ART35 fix2
                    g.FOR(0, n35 - 1, one35)
                return f35
            bv35_ = g.pure(KS + ':IsValidClass', Class=g.oget(g.get('GM'), 'G35BubCls', GCP))
            for k35, (n35, t35) in enumerate(((14, 0.05), (14, 1.15), (8, 2.05))):
                g.IF(g.pure(KM + ':BooleanAND', A=bv35_, B=g.expr('(G35W > 0.5) && (GBub35 < %.1f) && (e >= %.2f)' % (k35 + 0.5, t35), e=el29_)), bub35(n35))
            g.IF(g.expr('(G35W > 0.5) && (GBub35 > 0.5) && (GBub35 < 1.5) && (e >= 1.12)', e=el29_), lambda: g.play_at(SND('r27_meg_thrash'), g.loc(), 0.36))   # R27 #10: subtle tight second turbulence burst (replaced 13.3s amb_bubbles!)
            g.IF(g.expr('(GrabHits < 1.5) && (e >= 1.0)', e=el29_), hit29)
            g.IF(g.expr('(GrabHits < 2.5) && (e >= 2.0)', e=el29_), hit29)
            g.IF(g.pure(KM + ':BooleanOR', A=g.expr('e >= 2.5', e=el29_), B=g.oget(dv, 'Dead', DCP)), rel29)
        g.IF(g.pure(KM + ':BooleanAND', A=g.get('GrabOn'), B=g.pure(KS + ':IsValid', Object=dv)), grab29t, lambda: g.set('GrabOn', False))
        def bubk35(a35_, i35_):   # R22: strict nested IF(IsValid) — never evaluate GetActorLocation on pending-kill BP_EnhBubble inside pure BooleanAND!
            def chk_b35():
                def kill_b35():
                    g.call('/Script/Engine.Actor:K2_DestroyActor', self=a35_)
                    g.call(KA + ':Array_Set', TargetArray=g.get('G35Bubs'), Index=i35_, Item=None, bSizeToFit=False)
                g.IF(g.expr('z > w - 40.0', z=g.brk(g.loc(a35_))['Z'], w=g.oget(g.get('GM'), 'WaterSurfaceZ', GCP)), kill_b35)
            g.IF(g.pure(KS + ':IsValid', Object=a35_), chk_b35)
        g.IF(g.expr('n > 0', n=g.pure(KA + ':Array_Length', TargetArray=g.get('G35Bubs'))),
             lambda: (g.FOREACH(g.get('G35Bubs'), bubk35), g.IF(g.expr('!GrabOn && ((Now - GrabT0) > 10.0)'), lambda: g.call(KA + ':Array_Clear', TargetArray=g.get('G35Bubs')))))
        # bite: HC29 contact only (mouth zone touches the diver capsule, diver in the front half); damage 40 x difficulty (0.8/1.0/1.5)
        def bitechk():
            v = g.vsub(g.loc(dv), g.loc()); d = g.vlen(v)
            pr = g.vdot(g.pure('/Script/Engine.Actor:GetActorForwardVector'), v)
            trB_ = g.call(KS + ':LineTraceSingle', Start=g.loc(), End=g.loc(dv), TraceChannel='TraceTypeQuery1', bTraceComplex=True, DrawDebugType='None', bIgnoreSelf=True)   # los52: no bites through rock
            hbB_ = g.pure(GS + ':BreakHitResult', Hit=trB_['OutHit'])
            bkB_ = g.pure(KM + ':BooleanAND', A=trB_['ReturnValue'], B=g.pure(KM + ':Not_PreBool', A=g.pure(KM + ':EqualEqual_ObjectObject', A=hbB_['HitActor'], B=dv)))
            # HC29 (author): gap between the mouth zone and the diver capsule; <= 0 = touching. Mouth zone = sphere at 0.85 x half-length
            # ahead of the centre, radius 55 % of the body half-width + 20 cm; diver capsule r 34, half-height 55 (segment +-21 cm).
            fw29 = g.pure('/Script/Engine.Actor:GetActorForwardVector')
            mc29 = g.vadd(g.loc(), g.vmul(fw29, g.expr('0.85 * HalfLen * ScaleK')))
            mc39 = g.vadd(g.loc(), g.vmul(fw29, g.expr('0.60 * HalfLen * ScaleK')))
            dl29 = g.brk(g.vsub(g.loc(dv), mc29))
            dl39 = g.brk(g.vsub(g.loc(dv), mc39))
            be29 = g.brk(g.pure('/Script/Engine.BoxComponent:GetUnscaledBoxExtent', self=g.get('Body')))
            dz29 = g.expr('max(0.0, max(z, 0.0 - z) - 21.0)', z=dl29['Z'])
            dz39 = g.expr('max(0.0, max(z, 0.0 - z) - 21.0)', z=dl39['Z'])
            cd29 = g.pure(KM + ':Sqrt', A=g.expr('x * x + y * y + z * z + 0.000001', x=dl29['X'], y=dl29['Y'], z=dz29))
            cd39 = g.pure(KM + ':Sqrt', A=g.expr('x * x + y * y + z * z + 0.000001', x=dl39['X'], y=dl39['Y'], z=dz39))
            g.set('BiteGap', g.expr('min(c1, c2) - 34.0 - (0.55 * b * ScaleK + 20.0)', c1=cd29, c2=cd39, b=be29['Y']))
            def dobite():
                # R19+R39: reset miss/fakeout streak on hit + seamless handoff from Jaws pre-impact camera focus into GWGRAB35 / bite!
                g.set('MissStreak39', 0); g.set('Fakeout39', False)
                g.set('JawsAmbush', False); g.set('JawsCamFired', False); g.oset(dv, 'JawsFocus', False, DCP)
                bm = g.call(GCP + ':BiteMult', self=g.get('GM'), _exec=False)['M']
                g.set('BiteD', g.get('BiteGap')); g.set('BiteN', g.expr('BiteN + 1.0'))   # HC29 QA: contact gap at the bite
                def bite1():   # every other species (and White/Meg with GrabV29 = 0): the HC29 single bite, unchanged
                    g.call(DCP + ':ApplyBite', self=dv, Dmg=g.expr('BiteDamage * m', m=bm))
                    away29(); blood(g, g.vadd(g.loc(dv), g.vmul(g.vnorm(g.vsub(g.loc(), g.loc(dv))), 90.0)), 1.3)
                def grab0():   # GRAB29 start: hold 2.5 s (BiteCD / NextDecide parked, StrikeT0 re-armed), diver grabbed, first chomp at t = 0
                    g.set('GrabOn', True); g.set('GrabT0', g.get('Now')); g.set('GrabHits', 0.0); g.set('GrabBM', bm)
                    g.set('BiteCD', g.expr('Now + 30.0')); g.set('NextDecide', g.expr('Now + 30.0')); g.set('StrikeT0', g.get('Now')); g.oset(g.get('GM'), 'LastBiteAt', g.get('Now'), GCP)
                    g.oset(dv, 'Grabbed', True, DCP); g.oset(dv, 'GrabT0', g.get('Now'), DCP); g.oset(dv, 'GrabMeg', g.get('GrabMeg'), DCP)
                    g.oset(dv, 'GrabShark', g.pure('/Script/Engine.ActorComponent:GetOwner', self=g.pure('/Script/Engine.Actor:K2_GetRootComponent')), DCP)   # GRAB30
                    g.set('GBub35', 0.0); g.oset(dv, 'G35Q', g.pure(KM + ':FClamp', Value=g.oget(g.get('GM'), 'GwGrab35', GCP), Min=0.0, Max=1.0), DCP)   # GWGRAB35
                    g.call(KA + ':Array_Clear', TargetArray=g.get('G35Bubs'))   # ART35 fix2
                    g.play_at(SND('r27_meg_thrash'), g.loc(), 0.52)   # R27 #10: short restrained 0.56s underwater turbulence burst (replaced 14s fsh_heavy_swoosh + 13.3s amb_bubbles!)
                    g.call(KS + ':PrintString', InString=cat(g, '[grab29] start ', g.pure(KS + ':GetObjectName', Object=g.get('Species')), ' bm ', g.pure(KStr + ':Conv_DoubleToString', InDouble=bm)), bPrintToScreen=False, bPrintToLog=True)
                    hit29()
                # R31 Ambush/Blindside-ONLY Grab: only trigger grab when diver did NOT see the shark coming (dot < 0.35); facing the shark performs a normal bite!
                cm_g31_ = g.pure(GS + ':GetPlayerCameraManager', PlayerIndex=0)
                cf_g31_ = g.pure(KM + ':GetForwardVector', InRot=g.pure('/Script/Engine.PlayerCameraManager:GetCameraRotation', self=cm_g31_))
                see_dot31_ = g.vdot(cf_g31_, g.vnorm(g.vsub(g.loc(), g.loc(dv))))
                g.call(KS + ':PrintString', InString=cat(g, '[grab31] blindside dot=', g.pure(KStr + ':Conv_DoubleToString', InDouble=see_dot31_), ' grab29=', g.pure(KStr + ':Conv_BoolToString', InBool=g.get('Grab29'))), bPrintToScreen=False, bPrintToLog=True)
                g.IF(g.expr('Grab29 && (q > 0.5) && (sd < 0.35)', q=g.oget(g.get('GM'), 'GrabV29', GCP), sd=see_dot31_), grab0, bite1)
            g.IF(g.expr('(p >= 0.0) && !Fakeout39 && (BiteGap <= 56.0) && (Now >= BiteCD) && (Now - lb >= 5.5) && !bk', p=pr, bk=bkB_, lb=g.oget(g.get('GM'), 'LastBiteAt', GCP)), dobite)   # HC29+R39: reliable frontal jaw contact (never on Fakeout39!)
        g.IF(g.expr('(Behaviour == 1) && !x', x=g.oget(dv, 'Dead', DCP)), bitechk)
        # PM28 col (author): no shark<->diver swim-through either way. The shark moves by teleport offsets whose sweep ignores the diver (bites need
        # contact), so the diver capsule ended up inside / passed through the body. Body = tapered elliptic cylinder in the shark's local space
        # (half-length HalfLen x 0.95, radii = Body box Y/Z, 50 % at nose/tail) + the diver capsule radius (36 cm). Diver inside -> moved radially to the
        # surface (x1.04), swept so it never goes into rock. Same push whether the shark swims into the diver or the diver into the shark.
        def col28():
            T28 = g.pure('/Script/Engine.Actor:GetTransform')
            lc28 = g.brk(g.pure(KM + ':InverseTransformLocation', T=T28, Location=g.loc(dv)))
            be28 = g.brk(g.pure('/Script/Engine.BoxComponent:GetUnscaledBoxExtent', self=g.get('Body')))
            rd28 = g.expr('36.0 / max(0.2, ScaleK)')
            tp28 = g.expr('1.0 - 0.5 * min(1.0, (x / max(1.0, HalfLen)) * (x / max(1.0, HalfLen)))', x=lc28['X'])
            ry28 = g.expr('b * t + r', b=be28['Y'], t=tp28, r=rd28)
            rz28 = g.expr('c * t + r', c=be28['Z'], t=tp28, r=rd28)
            q28 = g.pure(KM + ':Sqrt', A=g.expr('(y / a) * (y / a) + (z / b) * (z / b) + 0.000001', y=lc28['Y'], z=lc28['Z'], a=ry28, b=rz28))
            def push28():
                up28 = b2f(g, g.expr('q < 0.08', q=q28))
                ny28 = g.expr('(1.0 - u) * 1.04 * y / q', u=up28, y=lc28['Y'], q=q28)
                nz28 = g.expr('(1.0 - u) * 1.04 * z / q + u * 1.04 * b', u=up28, z=lc28['Z'], q=q28, b=rz28)
                g.call('/Script/Engine.Actor:K2_SetActorLocation', self=dv, NewLocation=g.pure(KM + ':TransformLocation', T=T28, Location=g.vec(lc28['X'], ny28, nz28)), bSweep=True, bTeleport=False)
                g.set('ColPushN', g.expr('ColPushN + 1.0'))
            g.IF(g.expr('(max(x, 0.0 - x) < 0.95 * HalfLen + r) && (q < 1.0)', x=lc28['X'], r=rd28, q=q28), push28)
        g.IF(g.pure(KS + ':IsValid', Object=dv), col28)
    def menucruise():
        # R24 Main Menu Shark Overhaul: 100% identical physical forward-swimming procedural locomotion (AnimEnable=1.0,
        # HeadSteerYaw/Pitch, BankDeg, SwimThrust, 15-ft multi-whisker terrain cushion, wide sweeping canyon oval inside
        # deepened L_MainMenu safe band Z=-880..-180 from levels-env #234) — ZERO terrain clipping, ZERO awkward ellipse snaps!
        cm_ = g.pure(GS + ':GetPlayerCameraManager', PlayerIndex=0)
        clv_ = g.pure('/Script/Engine.PlayerCameraManager:GetCameraLocation', self=cm_)
        cl_ = g.pure(KM + ':BreakVector', InVec=clv_)
        cr_ = g.pure(KM + ':BreakRotator', InRot=g.pure('/Script/Engine.PlayerCameraManager:GetCameraRotation', self=cm_))
        cs_ = g.pure(KM + ':DegCos', A=cr_['Yaw']); sn_ = g.pure(KM + ':DegSin', A=cr_['Yaw'])
        sz_ = g.oget(g.get('GM'), 'WaterSurfaceZ', GCP)
        ztop_ = g.expr('s - 35.0', s=sz_); zbot_ = g.expr('z - 5500.0', z=cl_['Z'])
        def _trace_mz(px_, py_):
            tr_ = g.call(KS + ':LineTraceSingle', Start=g.vec(px_, py_, ztop_), End=g.vec(px_, py_, zbot_), TraceChannel='TraceTypeQuery1', bTraceComplex=True, DrawDebugType='None', bIgnoreSelf=True)
            hb_ = g.pure(GS + ':BreakHitResult', Hit=tr_['OutHit'])
            return g.pure(KM + ':SelectFloat', A=g.brk(hb_['Location'])['Z'], B=g.expr('z - 1400.0', z=cl_['Z']), bPickA=tr_['ReturnValue'])
        # First-frame open-water initialization cleanly ahead of MenuCam & high above deepened seabed (Z in -880..-180)
        def menu_init24():
            ix_ = g.expr('x + 1220.0 * c + 520.0 * s', x=cl_['X'], c=cs_, s=sn_)
            iy_ = g.expr('y + 1220.0 * s - 520.0 * c', y=cl_['Y'], s=sn_, c=cs_)
            igz_ = _trace_mz(ix_, iy_)
            iz_ = g.pure(KM + ':FClamp', Value=g.expr('max(z + 170.0, g + 480.0)', z=cl_['Z'], g=igz_), Min=g.expr('max(0.0 - 880.0, z + 100.0)', z=cl_['Z']), Max=g.expr('min(0.0 - 180.0, s - 190.0)', s=sz_))
            g.call('/Script/Engine.Actor:K2_SetActorLocation', NewLocation=g.vec(ix_, iy_, iz_), bSweep=False, bTeleport=True)
            g.call('/Script/Engine.Actor:K2_SetActorRotation', NewRotation=g.pure(KM + ':MakeRotator', Roll=0.0, Pitch=0.0, Yaw=g.expr('y + 88.0', y=cr_['Yaw'])), bTeleportPhysics=True)
            g.set('MZo60', iz_); g.set('YawVel', 0.0); g.set('PitchVel', 0.0); g.set('BankDeg', 0.0); g.set('SpdS', 0.95); g.set('MRdy71', True)
        g.IF(g.expr('!r', r=g.get('MRdy71')), menu_init24)
        # Wide majestic open-water sweeping target (~22 m across in front of the menu flyby camera)
        ph_ = g.expr('Now * 0.145')
        d1_ = g.expr('1280.0 + 360.0 * sin(p)', p=ph_)
        l1_ = g.expr('(0.0 - 1120.0) * cos(p)', p=ph_)
        tx_ = g.expr('x + d * c - l * s', x=cl_['X'], d=d1_, c=cs_, l=l1_, s=sn_)
        ty_ = g.expr('y + d * s + l * c', y=cl_['Y'], d=d1_, s=sn_, l=l1_, c=cs_)
        slm_ = g.brk(g.loc())
        # 5-point seabed trace around shark's current footprint + target to maintain massive >= 460 cm (15 ft) terrain clearance
        gz1_ = _trace_mz(slm_['X'], slm_['Y'])
        gz2_ = _trace_mz(g.expr('x + 360.0 * c', x=slm_['X'], c=cs_), g.expr('y + 360.0 * s', y=slm_['Y'], s=sn_))
        gz3_ = _trace_mz(g.expr('x - 360.0 * c', x=slm_['X'], c=cs_), g.expr('y - 360.0 * s', y=slm_['Y'], s=sn_))
        gz4_ = _trace_mz(tx_, ty_)
        gmax_ = g.pure(KM + ':FMax', A=g.pure(KM + ':FMax', A=gz1_, B=gz2_), B=g.pure(KM + ':FMax', A=gz3_, B=gz4_))
        wtz_ = g.pure(KM + ':FClamp', Value=g.expr('max(z + 170.0 + 48.0 * sin(Now * 0.28), m + 480.0)', z=cl_['Z'], m=gmax_), Min=g.expr('max(0.0 - 880.0, z + 100.0)', z=cl_['Z']), Max=g.expr('min(0.0 - 180.0, s - 190.0)', s=sz_))
        g.set('MZo60', g.pure(KM + ':FInterpTo', Current=g.get('MZo60'), Target=wtz_, DeltaTime=g.get('Dt'), InterpSpeed=1.8))
        mgoal_ = g.vec(tx_, ty_, g.get('MZo60'))
        # 15-ft Multi-whisker terrain cushion (identical anticipatory steering to gameplay!)
        mcur_ = g.pure('/Script/Engine.Actor:K2_GetActorRotation')
        mcb_ = g.pure(KM + ':BreakRotator', InRot=mcur_)
        mfv_ = g.pure(KM + ':GetForwardVector', InRot=mcur_); mrv_ = g.pure(KM + ':GetRightVector', InRot=mcur_); muv_ = g.pure(KM + ':GetUpVector', InRot=mcur_)
        mfb_ = g.brk(mfv_); mrb_ = g.brk(mrv_); mub_ = g.brk(muv_)
        morig_ = g.vadd(g.loc(), g.vmul(mfv_, 90.0))
        mdL_ = g.vec(g.expr('fx * 0.866 - rx * 0.500', fx=mfb_['X'], rx=mrb_['X']), g.expr('fy * 0.866 - ry * 0.500', fy=mfb_['Y'], ry=mrb_['Y']), g.expr('fz * 0.866 - rz * 0.500', fz=mfb_['Z'], rz=mrb_['Z']))
        mdR_ = g.vec(g.expr('fx * 0.866 + rx * 0.500', fx=mfb_['X'], rx=mrb_['X']), g.expr('fy * 0.866 + ry * 0.500', fy=mfb_['Y'], ry=mrb_['Y']), g.expr('fz * 0.866 + rz * 0.500', fz=mfb_['Z'], rz=mrb_['Z']))
        mdFD_ = g.vec(g.expr('fx * 0.906 - ux * 0.423', fx=mfb_['X'], ux=mub_['X']), g.expr('fy * 0.906 - uy * 0.423', fy=mfb_['Y'], uy=mub_['Y']), g.expr('fz * 0.906 - uz * 0.423', fz=mfb_['Z'], uz=mub_['Z']))
        mtrC  = g.call(KS + ':LineTraceSingle', Start=morig_, End=g.vadd(morig_, g.vmul(mfv_, 1050.0)), TraceChannel='TraceTypeQuery1', bTraceComplex=True, DrawDebugType='None', bIgnoreSelf=True)
        mtrL  = g.call(KS + ':LineTraceSingle', Start=morig_, End=g.vadd(morig_, g.vmul(g.vnorm(mdL_), 850.0)), TraceChannel='TraceTypeQuery1', bTraceComplex=True, DrawDebugType='None', bIgnoreSelf=True)
        mtrR  = g.call(KS + ':LineTraceSingle', Start=morig_, End=g.vadd(morig_, g.vmul(g.vnorm(mdR_), 850.0)), TraceChannel='TraceTypeQuery1', bTraceComplex=True, DrawDebugType='None', bIgnoreSelf=True)
        mtrFD = g.call(KS + ':LineTraceSingle', Start=morig_, End=g.vadd(morig_, g.vmul(g.vnorm(mdFD_), 620.0)), TraceChannel='TraceTypeQuery1', bTraceComplex=True, DrawDebugType='None', bIgnoreSelf=True)
        mdC  = g.pure(KM + ':SelectFloat', A=g.vdist(morig_, g.pure(GS + ':BreakHitResult', Hit=mtrC['OutHit'])['Location']),  B=1050.0, bPickA=mtrC['ReturnValue'])
        mdLv = g.pure(KM + ':SelectFloat', A=g.vdist(morig_, g.pure(GS + ':BreakHitResult', Hit=mtrL['OutHit'])['Location']),  B=850.0,  bPickA=mtrL['ReturnValue'])
        mdRv = g.pure(KM + ':SelectFloat', A=g.vdist(morig_, g.pure(GS + ':BreakHitResult', Hit=mtrR['OutHit'])['Location']),  B=850.0,  bPickA=mtrR['ReturnValue'])
        mdDv = g.pure(KM + ':SelectFloat', A=g.vdist(morig_, g.pure(GS + ':BreakHitResult', Hit=mtrFD['OutHit'])['Location']), B=620.0,  bPickA=mtrFD['ReturnValue'])
        ms_raw_ = g.pure(KM + ':FMax', A=g.pure(KM + ':FClamp', Value=g.expr('(1050.0 - d) / 590.0', d=mdC), Min=0.0, Max=1.0), B=g.pure(KM + ':FClamp', Value=g.expr('(850.0 - min(l, r)) / 420.0', l=mdLv, r=mdRv), Min=0.0, Max=1.0))
        mb_raw_ = g.pure(KM + ':SelectFloat', A=1.0, B=-1.0, bPickA=g.expr('r >= l', r=mdRv, l=mdLv))
        g.set('AvoidStr', g.pure(KM + ':FInterpTo', Current=g.get('AvoidStr'), Target=ms_raw_, DeltaTime=g.get('Dt'), InterpSpeed=3.0))
        g.set('AvoidBias', g.pure(KM + ':FInterpTo', Current=g.get('AvoidBias'), Target=mb_raw_, DeltaTime=g.get('Dt'), InterpSpeed=2.2))
        g.set('AvoidPitch', g.pure(KM + ':FInterpTo', Current=g.get('AvoidPitch'), Target=g.pure(KM + ':FClamp', Value=g.expr('(620.0 - d) / 360.0', d=mdDv), Min=0.0, Max=1.0), DeltaTime=g.get('Dt'), InterpSpeed=2.6))
        # Smooth physical steering (identical angular dynamics + banking + head-led spine contract!)
        mwant_ = g.pure(KM + ':BreakRotator', InRot=g.pure(KM + ':Conv_VectorToRotator', InVec=g.vsub(mgoal_, g.loc())))
        mdy0_ = g.pure(KM + ':NormalizeAxis', Angle=g.expr('a - b', a=mwant_['Yaw'], b=mcb_['Yaw']))
        mdy_ = g.expr('d * (1.0 - 0.88 * AvoidStr) + AvoidBias * AvoidStr * 95.0', d=mdy0_)
        mycap_ = g.expr('min(max(36.0, YawRate * 0.82), 46.0)')
        mycmd_ = g.pure(KM + ':FClamp', Value=g.expr('d * c / 38.0', d=mdy_, c=mycap_), Min=g.expr('0.0 - c', c=mycap_), Max=mycap_)
        g.set('YawVel', g.pure(KM + ':FInterpTo', Current=g.get('YawVel'), Target=mycmd_, DeltaTime=g.get('Dt'), InterpSpeed=2.1))
        g.set('BankDeg', g.pure(KM + ':FInterpTo', Current=g.get('BankDeg'), Target=g.pure(KM + ':FClamp', Value=g.expr('YawVel * 0.36'), Min=-22.0, Max=22.0), DeltaTime=g.get('Dt'), InterpSpeed=2.4))
        mtp_ = g.pure(KM + ':FClamp', Value=g.expr('p + AvoidPitch * 24.0', p=mwant_['Pitch']), Min=-18.0, Max=22.0)
        mpcmd_ = g.pure(KM + ':FClamp', Value=g.expr('(t - c) * 28.0 / 26.0', t=mtp_, c=mcb_['Pitch']), Min=-26.0, Max=26.0)
        g.set('PitchVel', g.pure(KM + ':FInterpTo', Current=g.get('PitchVel'), Target=mpcmd_, DeltaTime=g.get('Dt'), InterpSpeed=2.2))
        mnp_ = g.pure(KM + ':FClamp', Value=g.expr('c + PitchVel * Dt', c=mcb_['Pitch']), Min=-18.0, Max=22.0)
        mny_ = g.expr('c + YawVel * Dt', c=mcb_['Yaw'])
        g.call('/Script/Engine.Actor:K2_SetActorRotation', NewRotation=g.pure(KM + ':MakeRotator', Roll=g.get('BankDeg'), Pitch=mnp_, Yaw=mny_), bTeleportPhysics=False)
        # Forward cruising speed with 15-ft tangential sphere-cushion slide + smooth seabed/surface clamps
        mspd_ = g.expr('max(220.0, Speed * 0.92)')
        mfwd2_ = g.pure('/Script/Engine.Actor:GetActorForwardVector')
        mmvd_ = g.vmul(mfwd2_, g.expr('s * Dt', s=mspd_))
        mswp_ = g.call(KS + ':SphereTraceSingle', Start=g.loc(), End=g.vadd(g.loc(), g.vmul(mfwd2_, 460.0)), Radius=65.0, TraceChannel='TraceTypeQuery1', bTraceComplex=True, DrawDebugType='None', bIgnoreSelf=True)
        mshb_ = g.pure(GS + ':BreakHitResult', Hit=mswp_['OutHit'])
        def mslide_():
            msn_ = mshb_['Normal']
            msl_ = g.vsub(mmvd_, g.vmul(msn_, g.pure(KM + ':FMin', A=g.vdot(mmvd_, msn_), B=0.0)))
            g.call('/Script/Engine.Actor:K2_AddActorWorldOffset', DeltaLocation=g.vadd(msl_, g.vmul(msn_, g.expr('95.0 * Dt'))), bSweep=False, bTeleport=False)
        g.IF(mswp_['ReturnValue'], mslide_, lambda: g.call('/Script/Engine.Actor:K2_AddActorWorldOffset', DeltaLocation=mmvd_, bSweep=False, bTeleport=False))
        # Soft seabed/surface Z floor so shark stays cleanly inside L_MainMenu open-water band (-880..-180)
        slm2_ = g.brk(g.loc())
        clmp_z_ = g.pure(KM + ':FClamp', Value=slm2_['Z'], Min=g.expr('max(max(0.0 - 880.0, z + 80.0), m + 380.0)', z=cl_['Z'], m=gmax_), Max=g.expr('min(0.0 - 180.0, s - 175.0)', s=sz_))
        g.IF(g.expr('abs(z - c) > 1.0', z=slm2_['Z'], c=clmp_z_), lambda: g.call('/Script/Engine.Actor:K2_SetActorLocation', NewLocation=g.vec(slm2_['X'], slm2_['Y'], g.pure(KM + ':FInterpTo', Current=slm2_['Z'], Target=clmp_z_, DeltaTime=g.get('Dt'), InterpSpeed=3.8)), bSweep=False, bTeleport=False))
        # Re-enter cleanly if the menu flyby camera ever outruns the shark (> 3800 cm)
        g.IF(g.expr('d > 3800.0', d=g.vdist(g.loc(), clv_)), lambda: g.set('MRdy71', False))
        g.call('/Script/Engine.Actor:SetActorHiddenInGame', bNewHidden=False)
        # Feed EXACT 14-var procedural AnimBP contract (AnimEnable = 1.0!) so Main Menu movement is 100% identical to gameplay!
        g.set('Sp54On', 0.0); g.set('AnimEnable', 1.0); g.set('AmbushState', 0)
        g.set('HeadSteerYaw', g.pure(KM + ':FInterpTo', Current=g.get('HeadSteerYaw'), Target=g.pure(KM + ':FClamp', Value=g.expr('d * 0.48 + YawVel * 0.14', d=mdy_), Min=-25.0, Max=25.0), DeltaTime=g.get('Dt'), InterpSpeed=6.5))
        g.set('HeadSteerPitch', g.pure(KM + ':FInterpTo', Current=g.get('HeadSteerPitch'), Target=g.pure(KM + ':FClamp', Value=g.expr('(t - c) * 0.55 + PitchVel * 0.12', t=mtp_, c=mcb_['Pitch']), Min=-20.0, Max=20.0), DeltaTime=g.get('Dt'), InterpSpeed=6.0))
        g.set('TurnRateNorm', g.pure(KM + ':FInterpTo', Current=g.get('TurnRateNorm'), Target=g.pure(KM + ':FClamp', Value=g.expr('YawVel / max(YawRate, 1.0)'), Min=-1.0, Max=1.0), DeltaTime=g.get('Dt'), InterpSpeed=6.0))
        g.set('TurnTightness', g.pure(KM + ':FInterpTo', Current=g.get('TurnTightness'), Target=g.pure(KM + ':FClamp', Value=g.expr('abs(YawVel) * 2.0 * HalfLen * ScaleK / (57.3 * max(s, 60.0))', s=mspd_), Min=0.0, Max=1.0), DeltaTime=g.get('Dt'), InterpSpeed=5.5))
        g.set('PitchCurv', g.pure(KM + ':FInterpTo', Current=g.get('PitchCurv'), Target=g.pure(KM + ':FClamp', Value=g.expr('PitchVel / max(PitchRate, 1.0)'), Min=-1.0, Max=1.0), DeltaTime=g.get('Dt'), InterpSpeed=5.5))
        g.set('SpeedNorm', 0.50); g.set('SwimThrust', 0.72); g.set('ThrustEffort', 0.55); g.set('Effort', 0.55)
        g.set('FlinchAmt', 0.0); g.set('HitSeverity', 0.0); g.set('PanicAmt', 0.0)
        def menu_bs20():
            try:
                ai_m = g.pure('/Script/Engine.SkeletalMeshComponent:GetAnimInstance', self=g.get('Mesh'))
                c_m = g.cast(ai_m['ReturnValue'], unreal.AnimSingleNodeInstance.static_class(), 'Actor', unreal.Actor)
                g.call('/Script/Engine.AnimSingleNodeInstance:SetBlendSpacePosition', self=g.castout(c_m), InPosition=g.vec(0.0, g.get('ThrustEffort'), 0.0))
            except Exception:
                pass
        g.IF(g.get('BoneBend'), menu_bs20)
        g.call('/Script/Engine.SkeletalMeshComponent:SetPlayRate', self=g.get('Mesh'), Rate=1.04)
    def alive():
        mst_ = g.oget(g.get('GM'), 'MatchState', GCP)
        g.IF(g.expr('(m == 2)', m=mst_), livetick, lambda: (mvz28(g), g.IF(g.expr('m == 0', m=mst_), menucruise)))   # S28g mvz28
    g.IF(g.get('Dead'), deadtick, alive)
    BEL.compile_blueprint(Sbp)
    log('Shark errors', errors(Sbp))
except Exception:
    log('SHARK FAIL', traceback.format_exc())
# ============ 5. Spear (FUN_100154f0: speed x2 already in data, range despawn, impact, 5 s removal)
try:
    g = evg(Pbp); ev = g.event('ReceiveTick'); g.set('Dt', ev['DeltaSeconds'])
    HC29 = {}   # HC29: pure-node handoff onhit -> realhit29
    def bend15():   # s15 bend: spear pose = bone pose x stored relative, then the same BENDARC offset/rotation the material applies to the skin
        sk_ = g.pure('/Script/Engine.SceneComponent:GetSocketTransform', self=g.get('HMesh'), InSocketName=g.get('Bone'), TransformSpace='RTS_World')
        w0 = g.pure(KM + ':BreakTransform', InTransform=g.pure(KM + ':ComposeTransforms', A=g.get('BRelT'), B=sk_))
        ct = g.pure('/Script/Engine.SceneComponent:K2_GetComponentToWorld', self=g.get('HMesh'))
        pl = g.brk(g.pure(KM + ':InverseTransformLocation', T=ct, Location=w0['Location']))
        mt15 = g.call('/Script/Engine.PrimitiveComponent:CreateDynamicMaterialInstance', self=g.get('HMesh'), ElementIndex=0)   # s15b: fresh each tick (returns the shark's existing MID)
        bv15 = g.call('/Script/Engine.MaterialInstanceDynamic:K2_GetVectorParameterValue', self=mt15['ReturnValue'], ParameterName='BendBox')   # s15b2 impure
        bt15 = g.pure(KM + ':BreakColor', InColor=bv15['ReturnValue'])
        g.set('BBx', bt15['R']); g.set('BBy', bt15['G']); g.set('BBz', bt15['B']); g.set('BBw', bt15['A'])
        K = g.call('/Script/Engine.MaterialInstanceDynamic:K2_GetScalarParameterValue', self=mt15['ReturnValue'], ParameterName='Bend')['ReturnValue']
        g.set('BK', K); g.set('Dbg', 7)
        def bent():
            kk = g.expr('K * BBz / BBy', K=K)
            th = g.expr('(y - BBx) * kk', y=pl['Y'], kk=kk)
            co = g.pure(KM + ':Cos', A=th); si = g.pure(KM + ':Sin', A=th)
            nx = g.expr('x + (1.0 / kk - x) * (1.0 - c)', x=pl['X'], kk=kk, c=co)
            ny = g.expr('BBx + (1.0 / kk - x) * s', x=pl['X'], kk=kk, s=si)
            nl = g.pure(KM + ':TransformLocation', T=ct, Location=g.vec(nx, ny, pl['Z']))
            ax = g.pure('/Script/Engine.SceneComponent:GetUpVector', self=g.get('HMesh'))
            rr = g.pure(KM + ':ComposeRotators', A=w0['Rotation'], B=g.pure(KM + ':RotatorFromAxisAndAngle', Axis=ax, Angle=g.expr('0.0 - t * 57.2957795', t=th)))
            g.call('/Script/Engine.Actor:K2_SetActorLocationAndRotation', NewLocation=nl, NewRotation=rr, bSweep=False, bTeleport=False)
        def flat():
            # R27 #42: When Bend==0 (all 9 skeletal ABP_Spine54 sharks!), native K2_AttachToComponent tracks the bone with zero drift!
            pass
        g.IF(g.expr('abs(K) > 0.001 && BBw > 0.5 && BBy > 1.0', K=K), bent, flat)
    def init15():   # s15b2: set up from the spear's own attach parent (the shark's skeletal mesh + bone), first stuck tick
        par = g.pure('/Script/Engine.SceneComponent:GetAttachParent', self=g.pure('/Script/Engine.Actor:K2_GetRootComponent'))
        cc = g.cast(par, unreal.SkeletalMeshComponent.static_class())
        m15 = g.castout(cc)
        g.set('HMesh', m15); g.set('Bone', g.pure('/Script/Engine.Actor:GetAttachParentSocketName'))
        skt = g.pure('/Script/Engine.SceneComponent:GetSocketTransform', self=m15, InSocketName=g.get('Bone'), TransformSpace='RTS_World')
        g.set('BRelT', g.pure(KM + ':MakeRelativeTransform', A=g.pure('/Script/Engine.Actor:GetTransform'), RelativeTo=skt))
        mi = g.call('/Script/Engine.PrimitiveComponent:CreateDynamicMaterialInstance', self=m15, ElementIndex=0)   # s15b3: undo a bend present at the hit
        bvi = g.call('/Script/Engine.MaterialInstanceDynamic:K2_GetVectorParameterValue', self=mi['ReturnValue'], ParameterName='BendBox')
        bti = g.pure(KM + ':BreakColor', InColor=bvi['ReturnValue'])
        g.set('BBx', bti['R']); g.set('BBy', bti['G']); g.set('BBz', bti['B']); g.set('BBw', bti['A'])
        g.set('BK', g.call('/Script/Engine.MaterialInstanceDynamic:K2_GetScalarParameterValue', self=mi['ReturnValue'], ParameterName='Bend')['ReturnValue'])
        def unbend():
            cti = g.pure('/Script/Engine.SceneComponent:K2_GetComponentToWorld', self=m15)
            pb = g.brk(g.pure(KM + ':InverseTransformLocation', T=cti, Location=g.loc()))
            kk = g.expr('BK * BBz / BBy')
            sg = g.expr('kk / abs(kk)', kk=kk)
            th = g.pure(KM + ':Atan2', Y=g.expr('(ny - BBx) * sg', ny=pb['Y'], sg=sg), X=g.expr('(1.0 / kk - nx) * sg', kk=kk, nx=pb['X'], sg=sg))
            rho = g.expr('sg * sqrt((ny - BBx) * (ny - BBx) + (1.0 / kk - nx) * (1.0 / kk - nx))', sg=sg, ny=pb['Y'], kk=kk, nx=pb['X'])
            fl = g.pure(KM + ':TransformLocation', T=cti, Location=g.vec(g.expr('1.0 / kk - r', kk=kk, r=rho), g.expr('BBx + t / kk', t=th, kk=kk), pb['Z']))
            ax = g.pure('/Script/Engine.SceneComponent:GetUpVector', self=m15)
            fr = g.pure(KM + ':ComposeRotators', A=g.pure('/Script/Engine.Actor:K2_GetActorRotation'), B=g.pure(KM + ':RotatorFromAxisAndAngle', Axis=ax, Angle=g.expr('t * 57.2957795', t=th)))
            ft = g.pure(KM + ':MakeTransform', Location=fl, Rotation=fr, Scale=g.pure('/Script/Engine.Actor:GetActorScale3D'))
            g.set('BRelT', g.pure(KM + ':MakeRelativeTransform', A=ft, RelativeTo=skt)); g.set('Dbg', 9)
        g.IF(g.expr('abs(BK) > 0.001 && BBw > 0.5 && BBy > 1.0'), unbend)   # s15b3
        g.set('BOn', True); g.set('Dbg', 8)
    def stuck():
        g.IF(g.expr('!BOn && v', v=g.pure(KS + ':IsValid', Object=g.pure('/Script/Engine.SceneComponent:GetAttachParent', self=g.pure('/Script/Engine.Actor:K2_GetRootComponent')))), init15)
        g.IF(g.expr('BOn && v', v=g.pure(KS + ':IsValid', Object=g.get('HMesh'))), bend15)
        g.set('Life', g.expr('Life + Dt'))
        g.IF(g.expr('Life > 5.0'), lambda: g.call('/Script/Engine.Actor:K2_DestroyActor'))
    def fly():
        g.set('NewLoc', g.vadd(g.loc(), g.vmul(g.get('Vel'), g.get('Dt'))))
        tr = g.call(KS + ':LineTraceSingle', Start=g.loc(), End=g.get('NewLoc'), TraceChannel='TraceTypeQuery1', bTraceComplex=False, bIgnoreSelf=True)
        hb = g.pure(GS + ':BreakHitResult', Hit=tr['OutHit'])
        def miss32():   # MISS32: one roll per miss; if pass, stamp nearest eligible shark only
            def go32():
                g.set('MissSent', True)
                gmf32 = g.cast(g.pure(GS + ':GetGameMode'), GMc, 'Actor', unreal.Actor); gm32 = g.castout(gmf32)
                g.set('Rnd32', g.pure(KM + ':RandomFloat'))
                def no32():
                    g.call(KS + ':PrintString', InString='[miss32] spear miss no charge (roll)', bPrintToScreen=False, bPrintToLog=True)
                def yes32():
                    dv32 = g.castout(g.cast(g.pure(GS + ':GetPlayerPawn', PlayerIndex=0), Dc, 'Actor', unreal.Actor))
                    g.set('BestD32', 100000.0); g.set('BestSh32', None)
                    g.call(GS + ':GetAllActorsOfClass', ActorClass=Sc.get_path_name()); am32 = N(g, g.cur.get_owning_node())
                    def each32(el, i):
                        d32 = g.vdist(g.loc(el), g.loc(dv32))
                        el32 = g.expr('(d < r) && ok && (bh != 1) && (bh != 5) && ((bh != 4) || ds) && !gr && !xd && (Now >= bc) && ((Now - lb) >= 6.0) && (Now >= mt + cd) && (Now >= ca + gp)',
                                      d=d32, r=g.oget(gm32, 'MissR32', GCP), ok=g.oget(el, 'LosOK', SCP), bh=g.oget(el, 'Behaviour', SCP), ds=g.oget(el, 'Desp', SCP), gr=g.oget(el, 'GrabOn', SCP), xd=g.oget(dv32, 'Dead', DCP), bc=g.oget(el, 'BiteCD', SCP), lb=g.oget(gm32, 'LastBiteAt', GCP), mt=g.oget(el, 'MissT32', SCP), cd=g.oget(gm32, 'MissCD32', GCP), ca=g.oget(gm32, 'MissChgAt', GCP), gp=g.oget(gm32, 'MissGap32', GCP))
                        def take32():
                            g.set('BestD32', d32); g.set('BestSh32', el)
                        g.IF(g.expr('e && (d < BestD32)', e=el32, d=d32), take32)
                    g.FOREACH(am32['OutActors'], each32)
                    def stamp32():
                        sc32 = g.castout(g.cast(g.get('BestSh32'), Sc, 'Actor', unreal.Actor))
                        g.oset(sc32, 'MissAt', g.now(), SCP); g.oset(sc32, 'MissLoc', g.loc(), SCP)
                        g.call(KS + ':PrintString', InString='[miss32] spear miss pick nearest', bPrintToScreen=False, bPrintToLog=True)
                    def none32():
                        g.call(KS + ':PrintString', InString='[miss32] spear miss no eligible', bPrintToScreen=False, bPrintToLog=True)
                    g.IF(g.pure(KS + ':IsValid', Object=g.get('BestSh32')), stamp32, none32)
                g.IF(g.expr('(p > 0.0) && (Rnd32 < p)', p=g.oget(gm32, 'MissP32', GCP)), yes32, no32)
            g.IF(g.expr('!MissSent && (Range > 400.0)'), go32)
        def advance():   # HC29: fly on (open water, or a box-only graze past a shark); at range a missed spear sinks to the floor instead of vanishing
            g.call('/Script/Engine.Actor:K2_SetActorLocation', NewLocation=g.get('NewLoc'), bSweep=False, bTeleport=False)
            # CAND75r13: Spear cavitation bubbles REMOVED per author feedback!
            def sink29():
                g.set('Sink', True); g.set('Life', 0.0); miss32()   # MISS32
                g.set('Vel', g.vadd(g.vmul(g.vnorm(g.get('Vel')), 60.0), g.vec(0.0, 0.0, -260.0)))
                g.call('/Script/Engine.Actor:K2_SetActorRotation', NewRotation=g.pure(KM + ':MakeRotator', Roll=0.0, Pitch=-8.0, Yaw=g.pure(KM + ':BreakRotator', InRot=g.pure('/Script/Engine.Actor:K2_GetActorRotation'))['Yaw']), bTeleportPhysics=False)
            g.IF(g.expr('(dd > Range) && !Sink', dd=g.vdist(g.get('NewLoc'), g.get('Origin'))), sink29)
            def sinkt29():
                g.set('Life', g.expr('Life + Dt'))
                g.IF(g.expr('Life > 45.0'), lambda: g.call('/Script/Engine.Actor:K2_DestroyActor'))   # never found a floor (void / outside the map)
            g.IF(g.get('Sink'), sinkt29)
        def onhit():
            c = g.cast(hb['HitActor'], Sc)
            sh = g.castout(c)
            # cast success path continues on 'then'
            # s13e: impact on the body (ellipsoid inside the Body box), tip 2 cm in; attach to the closest bone below
            dW13 = g.vnorm(g.get('Vel'))
            # SPEARFLOAT38: ellipsoid frame follows Mesh yaw/pitch lead (YawLead/PitchLead); centre stays actor origin (Body box). Soft-off = actor transform.
            g.set('SF38', g.oget(g.castout(g.cast(g.pure(GS + ':GetGameMode'), GMc, 'Actor', unreal.Actor)), 'SpearFloat38', GCP))
            def t13_live():
                g.set('T13tmp', g.pure('/Script/Engine.Actor:GetTransform', self=sh))
            def t13_mesh():
                # CAND75r2 FIX: Mesh world rotation includes MeshYaw=-90 deg, which rotated the Body ellipsoid sideways and caused spears (e.g. bandspear3 vs Tiger Shark) to pass right through!
                # Use Actor rotation + ONLY the non-Spine54 YawLead/PitchLead delta so ellipsoid X always aligns nose-to-tail!
                ar13 = g.pure('/Script/Engine.Actor:K2_GetActorRotation', self=sh)
                sp54_off = g.expr('1.0 - max(0.0, min(1.0, s))', s=g.oget(sh, 'Sp54On', SCP))
                lead13 = g.pure(KM + ':MakeRotator', Roll=0.0, Pitch=g.expr('p * o', p=g.oget(sh, 'PitchLead', SCP), o=sp54_off), Yaw=g.expr('y * o', y=g.oget(sh, 'YawLead', SCP), o=sp54_off))
                rot13 = g.pure(KM + ':ComposeRotators', A=lead13, B=ar13)
                g.set('T13tmp', g.pure(KM + ':MakeTransform', Location=g.loc(sh), Rotation=rot13, Scale=g.pure('/Script/Engine.Actor:GetActorScale3D', self=sh)))
            g.IF(g.expr('SF38 > 0.5'), t13_mesh, t13_live)
            T13 = g.get('T13tmp')
            HC29.update(sh=sh, T13=T13, dW13=dW13)
            lo = g.brk(g.pure(KM + ':InverseTransformLocation', T=T13, Location=hb['Location']))
            ld = g.brk(g.pure(KM + ':InverseTransformDirection', T=T13, Direction=dW13))
            ex = g.brk(g.pure('/Script/Engine.BoxComponent:GetUnscaledBoxExtent', self=g.oget(sh, 'Body', SCP)))
            ax = dict(a=ex['X'], b=ex['Y'], c=ex['Z'])
            P = dict(lx=lo['X'], ly=lo['Y'], lz=lo['Z'], dx=ld['X'], dy=ld['Y'], dz=ld['Z'], **ax)
            # R27 #42: Tighter body ellipsoid (0.96*a, 0.62*b, 0.68*c) so belly near-misses never register as floating mid-air hits!
            QA = g.expr('(dx/(0.96*a))*(dx/(0.96*a)) + (dy/(0.62*b))*(dy/(0.62*b)) + (dz/(0.68*c))*(dz/(0.68*c)) + 0.000001', **P)
            QB = g.expr('2.0*((lx/(0.96*a))*(dx/(0.96*a)) + (ly/(0.62*b))*(dy/(0.62*b)) + (lz/(0.68*c))*(dz/(0.68*c)))', **P)
            QC = g.expr('(lx/(0.96*a))*(lx/(0.96*a)) + (ly/(0.62*b))*(ly/(0.62*b)) + (lz/(0.68*c))*(lz/(0.68*c)) - 1.0', **P)
            DI = g.expr('B*B - 4.0*A*C', A=QA, B=QB, C=QC)
            SQ = g.pure(KM + ':Sqrt', A=g.expr('max(x, 0.0)', x=DI))
            HT = g.expr('max((0.0 - B - s) / (2.0*A), 0.0)', A=QA, B=QB, s=SQ)          # entry along the flight ray
            TS = g.expr('(0.0 - B) / (2.0*A)', A=QA, B=QB)                               # closest approach (ray misses the body)
            HIT = b2f(g, g.expr('(x >= 0.0) && ((0.0 - b + s) >= 0.0)', x=DI, b=QB, s=SQ))   # HC29: the ray really enters the body ellipsoid (ahead, not behind)
            def comp13(k, sk):
                q = g.expr('l%s + d%s * t' % (k, k), t=TS, **P)
                qn = g.pure(KM + ':Sqrt', A=g.expr('((lx+dx*t)/(0.96*a))*((lx+dx*t)/(0.96*a)) + ((ly+dy*t)/(0.62*b))*((ly+dy*t)/(0.62*b)) + ((lz+dz*t)/(0.68*c))*((lz+dz*t)/(0.68*c)) + 0.000001', t=TS, **P))
                return g.expr('h * (l%s + d%s * t) + (1.0 - h) * q / n' % (k, k), h=HIT, t=HT, q=q, n=qn, **P)
            LOC13 = g.vec(comp13('x', 'a'), comp13('y', 'b'), comp13('z', 'c'))
            HC29['LOC13'] = LOC13
            g.IF(g.expr('(h > 0.5) && !Sink', h=HIT), lambda: realhit29(), advance)   # HC29: box-only graze / sinking spear = no hit, no damage
            g.cur = c['CastFailed']
            nonshark29()
        def realhit29():
            g.call('/Script/Engine.Actor:K2_SetActorLocation', NewLocation=hb['Location'], bSweep=False, bTeleport=False)
            g.set('Stuck', True)
            sh = HC29['sh']; T13 = HC29['T13']; dW13 = HC29['dW13']; LOC13 = HC29['LOC13']
            imp_w32 = g.pure(KM + ':TransformLocation', T=T13, Location=LOC13)
            g.set('StickLoc', g.vadd(imp_w32, g.vmul(dW13, 8.0)))
            g.call('/Script/Engine.Actor:K2_SetActorLocation', NewLocation=g.get('StickLoc'), bSweep=False, bTeleport=True)
            d = g.vdist(g.get('Origin'), hb['Location'])
            g.set('FM', 1.0)
            def fo():
                g.IF(g.expr('dd <= 0.6 * Range', dd=d), lambda: g.set('FM', 1.0),
                     lambda: g.IF(g.expr('dd <= Range', dd=d), lambda: g.set('FM', g.expr('((1.0 - dd / Range) / 0.6) * ((1.0 - dd / Range) / 0.6) * 0.6 + 0.4', dd=d)), lambda: g.set('FM', 0.1)))
            g.IF(g.get('Falloff'), fo)
            g.call(SCP + ':TakeHit', self=sh, Dir=g.expr('Direct * FM'), DRate=g.expr('DotRateV * FM'), DLen=g.get('DotLen'), DDelay=g.get('DotDelay'), HitLoc=g.get('StickLoc'), UseZones=g.get('Zones'))
            mesh13 = g.oget(sh, 'Mesh', SCP)   # R32 (Bug 00311): attach STRICTLY to closest animated body spine bone (head/neck/spine_01..10), never root or fin tips!
            fb13 = g.call('/Script/Engine.SkinnedMeshComponent:FindClosestBone_K2', self=mesh13, TestLocation=imp_w32, IgnoreScale=0.0, bRequirePhysicsAsset=False)
            g.set('BestBone32', fb13['ReturnValue'])
            g.set('BestBLoc32', g.pure('/Script/Engine.SceneComponent:GetSocketLocation', self=mesh13, InSocketName=fb13['ReturnValue']))
            g.set('BestBD32', 100000.0)
            for bn32_ in ('head', 'neck', 'spine_01', 'spine_02', 'spine_03', 'spine_04', 'spine_05', 'spine_06', 'spine_07', 'spine_08', 'spine_09', 'spine_10'):
                has_b32_ = g.pure('/Script/Engine.SceneComponent:DoesSocketExist', self=mesh13, InSocketName=bn32_)
                def chk_b32(bn_=bn32_):
                    bl32_ = g.pure('/Script/Engine.SceneComponent:GetSocketLocation', self=mesh13, InSocketName=bn_)
                    bd32_ = g.vdist(imp_w32, bl32_)
                    g.IF(g.expr('d < BestBD32', d=bd32_), lambda: (g.set('BestBD32', bd32_), g.set('BestBone32', bn_), g.set('BestBLoc32', bl32_)))
                g.IF(has_b32_, chk_b32)
            # R32 (Bug 00311): Embed spearhead solidly into flesh at true impact flank/back relative to animated spine bone (never buried inside centerline, never floating!)
            def clamp38():
                bw = g.get('BestBLoc32')
                be = g.brk(g.pure('/Script/Engine.BoxComponent:GetUnscaledBoxExtent', self=g.oget(sh, 'Body', SCP)))
                sc_sh = g.oget(sh, 'ScaleK', SCP)
                maxr = g.expr('max(10.0, min(28.0 * s, 0.44 * b * s))', b=be['Y'], s=sc_sh)
                maxz = g.expr('max(8.0, 0.42 * bz * s)', bz=be['Z'], s=sc_sh)
                dlt = g.vsub(imp_w32, bw)
                dlb = g.brk(dlt)
                dlt_z = g.vec(dlb['X'], dlb['Y'], g.pure(KM + ':FClamp', Value=dlb['Z'], Min=g.expr('0.0 - m', m=maxz), Max=maxz))
                dist = g.pure(KM + ':VSize', A=dlt_z)
                base32 = g.pure(KM + ':SelectVector', A=g.vadd(bw, g.vmul(g.vnorm(dlt_z), maxr)), B=g.vadd(bw, dlt_z), bPickA=g.expr('d > m', d=dist, m=maxr))
                g.set('StickLoc', g.vadd(base32, g.vmul(dW13, 8.0)))
                g.call('/Script/Engine.Actor:K2_SetActorLocation', NewLocation=g.get('StickLoc'), bSweep=False, bTeleport=True)
            g.IF(g.expr('SF38 > 0.5'), clamp38)
            g.call('/Script/Engine.Actor:K2_AttachToComponent', Parent=mesh13, SocketName=g.get('BestBone32'), LocationRule='KeepWorld', RotationRule='KeepWorld', ScaleRule='KeepWorld', bWeldSimulatedBodies=False)
            # s15 bend: remember bone-relative pose + the shark's BENDARC params (MID: InitSpecies made one per shark; CreateDynamicMaterialInstance returns it)
            sk15 = g.pure('/Script/Engine.SceneComponent:GetSocketTransform', self=mesh13, InSocketName=g.get('BestBone32'), TransformSpace='RTS_World')
            g.set('Dbg', 1)   # s15b stage counter
            g.set('BRelT', g.pure(KM + ':MakeRelativeTransform', A=g.pure('/Script/Engine.Actor:GetTransform'), RelativeTo=sk15))
            g.set('Dbg', 2)
            g.set('HMesh', mesh13); g.set('Bone', g.get('BestBone32')); g.set('BOn', True); g.set('Dbg', 3)
            g.set('Host', sh); g.set('Dbg', 4)
            mid15 = g.call('/Script/Engine.PrimitiveComponent:CreateDynamicMaterialInstance', self=mesh13, ElementIndex=0)
            g.set('HMID', mid15['ReturnValue'])
            g.set('Dbg', 5)
            bb15 = g.pure(KM + ':BreakColor', InColor=g.call('/Script/Engine.MaterialInstanceDynamic:K2_GetVectorParameterValue', self=mid15['ReturnValue'], ParameterName='BendBox')['ReturnValue'])   # PRUNE60: was pure (pruned -> BendBox 0)
            g.set('BBx', bb15['R']); g.set('BBy', bb15['G']); g.set('BBz', bb15['B']); g.set('BBw', bb15['A']); g.set('Dbg', 6)
            g.IF(g.pure(KS + ':IsValid', Object=g.get('ImpactSnd')), lambda: g.play_at(g.get('ImpactSnd'), hb['Location']), lambda: g.play_at(SND('wp_spear_hit'), hb['Location']))
        def nonshark29():   # non-shark impact (cast failed): rock / floor / wreck
            g.call('/Script/Engine.Actor:K2_SetActorLocation', NewLocation=hb['Location'], bSweep=False, bTeleport=False)
            g.set('Stuck', True)
            g.play_at(SND('wp_spear_hit_rock'), hb['Location']); miss32()   # MISS32
            # HC29: below the surface the spear stays where it hit (attached to it, no tick, no 5 s removal); at / above the surface: old 5 s removal
            gmf29 = g.cast(g.pure(GS + ':GetGameMode'), GMc, 'Actor', unreal.Actor)
            # CAND75r9: Spear terrain/wreck impact thud + tiny sediment bubble puff (Enhanced mode ONLY!)
            def rk_enh9():
                g.play_at(SND('cand75_rock_thud'), hb['Location'], 0.62)
                bcls_r = g.oget(g.castout(gmf29), 'G35BubCls', GCP)
                def sp_rb():
                    for _ in range(2):
                        tr_r = g.pure(KM + ':MakeTransform', Location=g.vadd(hb['Location'], g.vmul(g.pure(KM + ':RandomUnitVector'), 12.0)), Scale=g.vec(0.075, 0.075, 0.075))
                        ba_r = g.call(GS + ':BeginDeferredActorSpawnFromClass', ActorClass=bcls_r, SpawnTransform=tr_r, CollisionHandlingOverride='AlwaysSpawn')
                        g.call(GS + ':FinishSpawningActor', Actor=ba_r['ReturnValue'], SpawnTransform=tr_r)
                g.IF(g.pure(KS + ':IsValidClass', Class=bcls_r), sp_rb)
            g.IF(g.oget(g.castout(gmf29), 'EnhOn', GCP), rk_enh9)
            def floor29():
                g.set('Floor', True)
                g.IF(g.pure(KS + ':IsValid', Object=hb['HitComponent']), lambda: g.call('/Script/Engine.Actor:K2_AttachToComponent', Parent=hb['HitComponent'], LocationRule='KeepWorld', RotationRule='KeepWorld', ScaleRule='KeepWorld', bWeldSimulatedBodies=False))
                g.call('/Script/Engine.Actor:SetActorTickEnabled', bEnabled=False)
            g.IF(g.expr('z < w - 80.0', z=g.brk(hb['Location'])['Z'], w=g.oget(g.castout(gmf29), 'WaterSurfaceZ', GCP)), floor29)
        g.IF(tr['ReturnValue'], onhit, advance)   # HC29: miss = advance (range -> sink to the floor, was: destroyed at range)
    g.IF(g.get('Stuck'), stuck, fly)
    BEL.compile_blueprint(Pbp); log('Spear errors', errors(Pbp))
except Exception:
    log('SPEAR FAIL', traceback.format_exc())
# ============ 6. Resupply boat (spawn health {oxygen:300 ammo:9999 hitpoints:9999 use_text use_sound})
try:
    g = b_try
    dv = g.entry('Dv')
    bgm_ = g.cast(g.pure(GS + ':GetGameMode'), GMc, 'Actor', unreal.Actor); bcar_ = g.oget(g.castout(bgm_), 'CareerIdx', CP('BP_SharkGameMode'))   # C2 career
    def use():
        g.call(DCP + ':Resupply', self=dv, AddO2=g.get('OxygenAdd'), AddAmmo=g.get('AmmoAdd'), AddHP=0.0)
        msg30_ = g.pure(KM + ':SelectString', A='RESUPPLIED: AIR & AMMO (ONCE PER MISSION)', B=g.get('UseText'), bPickA=g.expr('c >= 0', c=bcar_))
        g.call(DCP + ':ShowMsg', self=dv, Text=msg30_, Secs=3.0)
        g.set('NextUse', g.expr('n + 10.0', n=g.now()))
        def once_():   # C2 + R30 career: original resupply boat works ONCE per career mission (no unlimited equipment refills!); random mode keeps unlimited 10 s reuse
            g.set('Used', True)
            g.call(KS + ':PrintString', InString='[career] resupply boat used (once per level)', bPrintToScreen=False, bPrintToLog=True)
        g.IF(g.expr('c >= 0', c=bcar_), once_)
    def no_():
        g.IF(g.expr('Used'), lambda: (g.IF(g.expr('n >= NextUse', n=g.now()), lambda: (g.call(DCP + ':ShowMsg', self=dv, Text='BOAT RESUPPLY ALREADY USED', Secs=2.4), g.set('NextUse', g.expr('n + 4.5', n=g.now())))), g.call(KS + ':PrintString', InString='[career] resupply boat already used - no resupply', bPrintToScreen=False, bPrintToLog=True)),
             lambda: g.call(KS + ':PrintString', InString='[boat] overlap ignored (spawn grace / reuse wait)', bPrintToScreen=False, bPrintToLog=True))   # AJ31
    # R31 (Bugs 00289/00297/00301): Strict near-surface hull-hugging resupply guard inside TryResupply29 itself!
    pl_tr31_ = g.brk(g.loc(dv)); bl_tr31_ = g.brk(g.loc())
    dxy_tr31_ = g.pure(KM + ':Sqrt', A=g.expr('(px - bx) * (px - bx) + (py - by) * (py - by)', px=pl_tr31_['X'], bx=bl_tr31_['X'], py=pl_tr31_['Y'], by=bl_tr31_['Y']))
    in_env31_ = g.expr('(d <= (BoatRadXY29 + 30.0)) && (pz >= (WaterZ29 - 160.0))', d=dxy_tr31_, pz=pl_tr31_['Z'])
    g.IF(in_env31_, lambda: g.IF(g.expr('(n >= NextUse) && !Used && !dd', n=g.now(), dd=g.oget(dv, 'Dead', DCP)), use, no_))   # C3 + R31: must be near surface right by boat hull!
    g = evg(Bbp); g.event('ReceiveBeginPlay')   # AJ31: spawn grace - overlaps in the first 6 s after the boat spawns (StartHunt, with the diver) are ignored
    g.set('NextUse', g.expr('n + 6.0', n=g.now()))
    g.set('NextChk29', g.expr('n + 6.2', n=g.now()))
    g = evg(Bbp); ev = g.event('ReceiveActorBeginOverlap')
    c = g.cast(ev['OtherActor'], Dc)
    g.call(CP('BP_ResupplyBoat') + ':TryResupply29', Dv=g.castout(c))
    # R29 #15: Lightweight 0.25s proximity check under/beside the boat hull (fixes staying inside trigger past 6s grace & huge boats like L_Mystery!)
    g = evg(Bbp); g.event('ReceiveTick')
    def chk_prox29():
        g.set('NextChk29', g.expr('n + 0.25', n=g.now()))
        pw29 = g.pure(GS + ':GetPlayerPawn', PlayerIndex=0)
        def with_pw29():
            cd29 = g.cast(pw29, Dc, 'Actor', unreal.Actor); dv29 = g.castout(cd29)
            pl29 = g.brk(g.loc(dv29)); bl29 = g.brk(g.loc())
            dxy29 = g.pure(KM + ':Sqrt', A=g.expr('(px - bx) * (px - bx) + (py - by) * (py - by)', px=pl29['X'], bx=bl29['X'], py=pl29['Y'], by=bl29['Y']))
            in_z29 = g.expr('pz >= (WaterZ29 - 160.0)', pz=pl29['Z'])
            g.IF(g.expr('(d <= BoatRadXY29) && iz', d=dxy29, iz=in_z29), lambda: g.call(CP('BP_ResupplyBoat') + ':TryResupply29', Dv=dv29))
        g.IF(g.pure(KS + ':IsValid', Object=pw29), with_pw29)
    g.IF(g.expr('(n >= NextChk29) && (n >= NextUse) && !Used', n=g.now()), chk_prox29)
    BEL.compile_blueprint(Bbp); log('Boat errors', errors(Bbp))
except Exception:
    log('BOAT FAIL', traceback.format_exc())
# ============ 6b. C1 career trigger volume (original bonus_area / quest_area avolume; spawned by StartHunt)
try:
    g = evg(CAbp); g.event('ReceiveBeginPlay')
    g.call('/Script/Engine.BoxComponent:SetBoxExtent', self=g.get('Area'), InBoxExtent=g.get('Ext'), bUpdateOverlaps=True)
    g = evg(CAbp); ev = g.event('ReceiveActorBeginOverlap')
    c = g.cast(ev['OtherActor'], Dc)
    gc_ = g.cast(g.pure(GS + ':GetGameMode'), GMc, 'Actor', unreal.Actor)
    g.call(CP('BP_SharkGameMode') + ':CareerArea', self=g.castout(gc_), Kind=g.get('Kind'))
    BEL.compile_blueprint(CAbp); log('CareerArea errors', errors(CAbp))
except Exception:
    log('CAREERAREA FAIL', traceback.format_exc())
# ============ 7. Fish (bigfish/sfish_herd: wander around home, scatter from the diver + CAND75r8 Living Ocean Native Ecology + Predator Scatter)
try:
    g = evg(Fbp); g.event('ReceiveBeginPlay'); g.set('Home', g.loc()); g.set('Goal', g.loc())
    g.set('TickN27', g.pure(KM + ':RandomIntegerInRange', Min=0, Max=3))   # R27 #24/#41: stagger 4-tick obstacle probes across fish!
    g.set('SpeedCmS', g.pure(KM + ':RandomFloatInRange', Min=24.0, Max=36.0))   # coral_fish07 0.14 m/s x1.5 world scale ~ 31 cm/s
    g.set('PatrolR', 600.0)
    gmc_f = g.cast(g.pure(GS + ':GetGameMode'), GMc, 'Actor', unreal.Actor)
    g.set('GMRef75', g.castout(gmc_f))
    g.IF(g.pure(KS + ':IsValid', Object=g.get('GMRef75')), lambda: g.set('WaterZF', g.oget(g.get('GMRef75'), 'WaterSurfaceZ', GCP)))
    hb_f25_ = g.brk(g.get('Home'))
    g.set('Home', g.vec(hb_f25_['X'], hb_f25_['Y'], g.pure(KM + ':FMin', A=hb_f25_['Z'], B=g.expr('WaterZF - 140.0'))))
    g.set('Goal', g.get('Home'))
    # Rotate native PMD fish (+Y nose) to +X Actor forward cleanly!
    g.call('/Script/Engine.SceneComponent:K2_SetRelativeRotation', self=g.get('Mesh'), NewRotation=g.pure(KM + ':MakeRotator', Roll=0.0, Pitch=0.0, Yaw=-90.0), bSweep=False, bTeleport=True)

    # CAND75r8: Stock herd diversity (EcoKind==0 && Species==0) mixes 6 authentic native CoralFish species instead of clones of CoralFish07!
    def stock_div75():
        g.set('TintI', g.pure(KM + ':RandomIntegerInRange', Min=0, Max=5))
        stock_sp75 = [
            ('/Game/Shark/Test29/Fidelity/CoralFish01/SK_CoralFish01', '/Game/Shark/Test29/Fidelity/CoralFish01/SK_CoralFish01_Anim', 2.8, 3.8),
            ('/Game/Shark/Test29/Fidelity/CoralFish04/SK_CoralFish04', '/Game/Shark/Test29/Fidelity/CoralFish04/SK_CoralFish04_Anim', 2.9, 3.9),
            ('/Game/Shark/Fish/SK_CoralFish07/SK_CoralFish07/SkeletalMeshes/SK_CoralFish07', '/Game/Shark/Fish/SK_CoralFish07/SK_CoralFish07/SkeletalMeshes/SK_CoralFish07_Anim', 2.5, 3.4),
            ('/Game/Shark/Test29/Fidelity/CoralFish08/SK_CoralFish08', '/Game/Shark/Test29/Fidelity/CoralFish08/SK_CoralFish08_Anim', 3.4, 4.5),
            ('/Game/Shark/Test29/Fidelity/CoralFish10/SK_CoralFish10', '/Game/Shark/Test29/Fidelity/CoralFish10/SK_CoralFish10_Anim', 3.6, 4.8),
            ('/Game/Shark/Test29/Fidelity/CoralFish13/SK_CoralFish13', '/Game/Shark/Test29/Fidelity/CoralFish13/SK_CoralFish13_Anim', 2.8, 3.7),
        ]
        for idx75, (mp75, ap75, slo75, shi75) in enumerate(stock_sp75):
            def set_st75(mp75=mp75, ap75=ap75, slo75=slo75, shi75=shi75):
                g.call('/Script/Engine.SkeletalMeshComponent:SetSkeletalMeshAsset', self=g.get('Mesh'), NewMesh=A(mp75).get_path_name())
                g.call('/Script/Engine.SkeletalMeshComponent:PlayAnimation', self=g.get('Mesh'), NewAnimToPlay=A(ap75).get_path_name(), bLooping=True)
                sc_s = g.pure(KM + ':RandomFloatInRange', Min=slo75, Max=shi75)
                g.call('/Script/Engine.SceneComponent:SetRelativeScale3D', self=g.get('Mesh'), NewScale3D=g.vec(sc_s, sc_s, sc_s))
            g.IF(g.expr('TintI == %d' % idx75), set_st75)
    g.IF(g.expr('(EcoKind == 0) && (Species == 0)'), lambda: g.IF(g.pure(KS + ':IsValid', Object=g.get('GMRef75')), lambda: g.IF(g.oget(g.get('GMRef75'), 'EnhOn', GCP), stock_div75)))

    # R23: Smooth wide-turning marine ecology (widened PatrolR, realistic MaxYawF deg/s per species — ZERO tight hairpin snaps!)
    eco_specs75 = [
        # (EcoKind, mesh, anim, scale_lo, scale_hi, spd_lo, spd_hi, patrol_r, flee_d, max_yaw_deg_s, mat_override)
        (1,  '/Game/Shark/Test29/Fidelity/Swordfish/SK_Swordfish',   '/Game/Shark/Test29/Fidelity/Swordfish/SK_SwordfishSwim',   2.1, 2.7, 115.0, 155.0, 3200.0, 480.0, 24.0, None),
        (2,  '/Game/Shark/Test29/Fidelity/Barracuda/SK_Barracuda',   '/Game/Shark/Test29/Fidelity/Barracuda/SK_BarracudaSwim',   1.8, 2.4,  78.0, 118.0, 2700.0, 420.0, 26.0, None),
        (3,  '/Game/Shark/Test29/Fidelity/Grouper/SK_Grouper',       '/Game/Shark/Test29/Fidelity/Grouper/SK_GrouperSwim',       1.05, 1.42, 42.0, 62.0, 1400.0, 360.0, 28.0, None),
        (4,  '/Game/Shark/Test29/Fidelity/Tunny01/SK_Tunny01',       '/Game/Shark/Test29/Fidelity/Tunny01/SK_Tunny01Swim',       2.1, 2.7, 118.0, 160.0, 3400.0, 460.0, 25.0, None),
        (5,  '/Game/Shark/Test29/Fidelity/Tunny02/SK_Tunny02',       '/Game/Shark/Test29/Fidelity/Tunny02/SK_Tunny02Swim',       2.0, 2.6, 108.0, 148.0, 3200.0, 440.0, 25.0, None),
        (6,  '/Game/Shark/Test29/Fidelity/Silemon/SK_Silemon',       '/Game/Shark/Test29/Fidelity/Silemon/SK_SilemonSwim',       0.85, 1.15, 88.0, 124.0, 2600.0, 420.0, 28.0, None),
        (7,  '/Game/Shark/Test29/Fidelity/Octopus/SK_Octopus',       '/Game/Shark/Test29/Fidelity/Octopus/SK_OctopusSwim',       2.5, 3.3,  36.0,  54.0, 1100.0, 340.0, 30.0, None),
        (8,  '/Game/Shark/Test29/Fidelity/Muraena01/SK_Muraena01',   '/Game/Shark/Test29/Fidelity/Muraena01/SK_Muraena01Swim',   3.1, 4.0,  46.0,  66.0, 1250.0, 350.0, 32.0, None),
        (9,  '/Game/Shark/Test29/Fidelity/Dolphin/SK_Dolphin',       '/Game/Shark/Test29/Fidelity/Dolphin/SK_DolphinSwim',       4.0, 4.9, 130.0, 170.0, 3600.0, 520.0, 24.0, None),
        (10, '/Game/Shark/Test29/Fidelity/CoralFish02/SK_CoralFish02','/Game/Shark/Test29/Fidelity/CoralFish02/SK_CoralFish02_Anim', 1.8, 2.5, 42.0, 62.0, 1350.0, 340.0, 44.0, None),
        (11, '/Game/Shark/Test29/Fidelity/CoralFish03/SK_CoralFish03','/Game/Shark/Test29/Fidelity/CoralFish03/SK_CoralFish03_Anim', 1.5, 2.1, 46.0, 68.0, 1450.0, 350.0, 44.0, None),
        (12, '/Game/Shark/Test29/Fidelity/CoralFish05/SK_CoralFish05','/Game/Shark/Test29/Fidelity/CoralFish05/SK_CoralFish05_Anim', 3.4, 4.4, 34.0, 52.0, 1200.0, 320.0, 42.0, None),
        (13, '/Game/Shark/Test29/Fidelity/CoralFish06/SK_CoralFish06','/Game/Shark/Test29/Fidelity/CoralFish06/SK_CoralFish06_Anim', 2.0, 2.8, 44.0, 64.0, 1400.0, 340.0, 44.0, None),
        (14, '/Game/Shark/Test29/Fidelity/CoralFish09/SK_CoralFish09','/Game/Shark/Test29/Fidelity/CoralFish09/SK_CoralFish09_Anim', 2.2, 3.0, 36.0, 54.0, 1250.0, 330.0, 44.0, None),
        (15, '/Game/Shark/Test29/Fidelity/CoralFish12/SK_CoralFish12','/Game/Shark/Test29/Fidelity/CoralFish12/SK_CoralFish12_Anim', 2.0, 2.7, 48.0, 70.0, 1500.0, 360.0, 44.0, None),
        # CAND75r9 Colossal Ocean Giants, Bioluminescent Deep-Sea Jellyfish & Reef Seahorses!
        (16, '/Game/Shark/Test29/Fidelity/Whale/SK_Whale',           '/Game/Shark/Test29/Fidelity/Whale/SK_Whale_Anim',           2.0, 2.4,  72.0,  96.0, 4400.0, 180.0, 12.0, None),
        (17, '/Game/Shark/Test29/Fidelity/Rhiniodon/SK_Rhiniodon',   '/Game/Shark/Test29/Fidelity/Rhiniodon/SK_Rhiniodon_Anim',   2.2, 2.6,  68.0,  92.0, 3800.0, 220.0, 14.0, None),
        (18, '/Game/Shark/Test29/Fidelity/Orca/SK_Orca',             '/Game/Shark/Test29/Fidelity/Orca/SK_Orca_Anim',             1.45, 1.75, 105.0, 138.0, 3600.0, 260.0, 18.0, None),
        (19, '/Game/Shark/Test29/Fidelity/JellyFish01/SK_JellyFish01','/Game/Shark/Test29/Fidelity/JellyFish01/SK_JellyFish01_Anim', 10.0, 14.5, 14.0, 22.0, 1100.0, 160.0, 20.0, '/Game/Shark/Test29/Fidelity/JellyMat/MI_FidJellyFish01_T'),
        (20, '/Game/Shark/Test29/Fidelity/JellyFish02/SK_JellyFish02','/Game/Shark/Test29/Fidelity/JellyFish02/SK_JellyFish02_Anim', 10.0, 14.5, 14.0, 22.0, 1100.0, 160.0, 20.0, '/Game/Shark/Test29/Fidelity/JellyMat/MI_FidJellyFish02_T'),
        (21, '/Game/Shark/Test29/Fidelity/SeaHorse/SK_SeaHorse',     '/Game/Shark/Test29/Fidelity/SeaHorse/SK_SeaHorse_Anim',     6.0, 8.5,  16.0,  24.0,  680.0, 240.0, 34.0, None),
    ]
    for ek_, mp_, ap_, slo_, shi_, vlo_, vhi_, pr_, fd_, ts_, mo_ in eco_specs75:
        def set_eco75(mp_=mp_, ap_=ap_, slo_=slo_, shi_=shi_, vlo_=vlo_, vhi_=vhi_, pr_=pr_, fd_=fd_, ts_=ts_, mo_=mo_):
            g.call('/Script/Engine.SkeletalMeshComponent:SetSkeletalMeshAsset', self=g.get('Mesh'), NewMesh=A(mp_).get_path_name())
            g.call('/Script/Engine.SkeletalMeshComponent:PlayAnimation', self=g.get('Mesh'), NewAnimToPlay=A(ap_).get_path_name(), bLooping=True)
            if mo_ and A(mo_) is not None:
                g.call('/Script/Engine.PrimitiveComponent:SetMaterial', self=g.get('Mesh'), ElementIndex=0, Material=A(mo_).get_path_name())
            sc_e = g.pure(KM + ':RandomFloatInRange', Min=slo_, Max=shi_)
            g.call('/Script/Engine.SceneComponent:SetRelativeScale3D', self=g.get('Mesh'), NewScale3D=g.vec(sc_e, sc_e, sc_e))
            g.set('SpeedCmS', g.pure(KM + ':RandomFloatInRange', Min=vlo_, Max=vhi_))
            g.set('PatrolR', pr_); g.set('FleeDist', fd_); g.set('MaxYawF', ts_)
        g.IF(g.expr('EcoKind == %d' % ek_), set_eco75)

    # fix45 fish: rule-driven look per Species (0 = stock coral fish, untouched); species table baked from fish_rules.json (+Mods)
    import fish_rules as FR45; FRR45 = FR45.load()
    for l_ in FR45.LOG: log('FISHRULES ' + l_)
    for sp45 in FR45.fish_species(FRR45):
        def look45(sp45=sp45):
            g.call('/Script/Engine.SkeletalMeshComponent:SetSkeletalMeshAsset', self=g.get('Mesh'), NewMesh=A(sp45['mesh']).get_path_name())   # fix45c: path string (raw object pinned as null)
            g.call('/Script/Engine.SkeletalMeshComponent:PlayAnimation', self=g.get('Mesh'), NewAnimToPlay=A(sp45['anim']).get_path_name(), bLooping=True)
            sc45 = g.pure(KM + ':RandomFloatInRange', Min=float(sp45['scale'][0]), Max=float(sp45['scale'][1]))
            g.call('/Script/Engine.SceneComponent:SetRelativeScale3D', self=g.get('Mesh'), NewScale3D=g.vec(sc45, sc45, sc45))
            g.set('TintI', g.pure(KM + ':RandomIntegerInRange', Min=0, Max=len(sp45['tints']) - 1))
            for k45, c45 in enumerate(sp45['tints']):
                g.IF(g.expr('TintI == %d' % k45), lambda c45=c45: g.call('/Script/Engine.MeshComponent:SetVectorParameterValueOnMaterials', self=g.get('Mesh'), ParameterName='Tint', ParameterValue=g.vec(float(c45[0]), float(c45[1]), float(c45[2]))))
        g.IF(g.expr('(EcoKind == 0) && (Species == %d)' % sp45['id']), look45)
    log('fish species baked', [sp45['id'] for sp45 in FR45.fish_species(FRR45)])
    g = evg(Fbp); ev = g.event('ReceiveTick'); g.set('Now', g.now())
    fdt31_ = g.pure(KM + ':FClamp', Value=ev['DeltaSeconds'], Min=0.001, Max=0.08)
    g.IF(g.pure(KS + ':IsValid', Object=g.get('GMRef75')), lambda: g.set('WaterZF', g.oget(g.get('GMRef75'), 'WaterSurfaceZ', GCP)))
    def fcz25(v_vec, margin=140.0):
        vb_ = g.brk(v_vec)
        return g.vec(vb_['X'], vb_['Y'], g.pure(KM + ':FMin', A=vb_['Z'], B=g.expr('WaterZF - %s' % margin)))
    pawn = g.pure(GS + ':GetPlayerPawn', PlayerIndex=0)
    d = g.vdist(g.loc(pawn), g.loc())
    def scatter():
        g.set('Goal', fcz25(g.vadd(g.loc(), g.vmul(g.vnorm(g.vsub(g.loc(), g.loc(pawn))), 480.0)), 140.0)); g.set('NextGoal', g.expr('Now + 2.0'))
    def scatter_shark75():
        sl75 = g.oget(g.get('GMRef75'), 'StrikeLoc75', GCP)
        g.set('Goal', fcz25(g.vadd(g.loc(), g.vmul(g.vnorm(g.vsub(g.loc(), sl75)), 950.0)), 140.0)); g.set('NextGoal', g.expr('Now + 2.2'))
        g.set('Radius', 1000.0)
    def wander():
        # R23+R25: Forward-biased smooth arc goals strictly underwater (<= WaterZF - 140 cm)
        fw_w = g.brk(g.pure('/Script/Engine.Actor:GetActorForwardVector'))
        th_w = g.pure(KM + ':RandomFloatInRange', Min=-1.15, Max=1.15)
        fx_w = g.expr('x * cos(t) - y * sin(t)', x=fw_w['X'], y=fw_w['Y'], t=th_w)
        fy_w = g.expr('x * sin(t) + y * cos(t)', x=fw_w['X'], y=fw_w['Y'], t=th_w)
        dist_w = g.pure(KM + ':RandomFloatInRange', Min=g.expr('max(450.0, PatrolR * 0.45)'), Max=g.expr('max(750.0, PatrolR * 0.85)'))
        cand_w = g.vadd(g.loc(), g.vec(g.expr('a * d', a=fx_w, d=dist_w), g.expr('b * d', b=fy_w, d=dist_w), g.pure(KM + ':RandomFloatInRange', Min=-90.0, Max=90.0)))
        # Gently bias back toward Home when drifting beyond PatrolR
        home_pull = g.vadd(g.get('Home'), g.vmul(g.vnorm(g.vsub(cand_w, g.get('Home'))), g.expr('PatrolR * 0.72')))
        raw_g75 = g.pure(KM + ':SelectVector', A=home_pull, B=cand_w, bPickA=g.expr('hd > PatrolR', hd=g.vdist(cand_w, g.get('Home'))))
        g.set('Goal', fcz25(raw_g75, 140.0))
        g.set('NextGoal', g.expr('Now + 6.5 + 7.5 * r', r=g.pure(KM + ':RandomFloat')))
    sv45 = g.pure(KS + ':IsValid', Object=g.get('School'))   # fix45b fish
    def follow45(): g.set('Goal', fcz25(g.vadd(g.loc(g.get('School')), g.get('Offs')), 140.0))
    # CAND75r8/r9: Predator Fish-Scatter ambush warning (Enhanced mode ONLY, never scatters colossal ocean giants EcoKind 16..18!)
    g.set('ShSc75', False)
    def chk_sh_sc75():
        g.set('ShSc75', g.expr('e && (EcoKind < 16) && (Now - st < 1.6) && (sd < 1600.0)', e=g.oget(g.get('GMRef75'), 'EnhOn', GCP), st=g.oget(g.get('GMRef75'), 'StrikeTime75', GCP), sd=g.vdist(g.loc(), g.oget(g.get('GMRef75'), 'StrikeLoc75', GCP))))
    g.IF(g.pure(KS + ':IsValid', Object=g.get('GMRef75')), chk_sh_sc75)
    # R23+R24+R27 #24/#41: Staggered 4-tick 3-whisker terrain avoidance + >4500cm distance LOD (cuts complex raycast CPU by >75% with ZERO loss in smooth swimming!)
    g.set('TickN27', g.expr('TickN27 + 1'))
    def fish_probe27():
        f_rot_ = g.pure('/Script/Engine.Actor:K2_GetActorRotation')
        ffv_ = g.pure(KM + ':GetForwardVector', InRot=f_rot_); frv_ = g.pure(KM + ':GetRightVector', InRot=f_rot_)
        ffb_ = g.brk(ffv_); frb_ = g.brk(frv_)
        fplen_ = g.pure(KM + ':FClamp', Value=g.expr('SpeedCmS * 3.5'), Min=340.0, Max=620.0)
        fplen_s_ = g.expr('p * 0.84', p=fplen_)
        fdL_ = g.vec(g.expr('fx * 0.829 - rx * 0.559', fx=ffb_['X'], rx=frb_['X']), g.expr('fy * 0.829 - ry * 0.559', fy=ffb_['Y'], ry=frb_['Y']), g.expr('fz * 0.829 - rz * 0.559', fz=ffb_['Z'], rz=frb_['Z']))
        fdR_ = g.vec(g.expr('fx * 0.829 + rx * 0.559', fx=ffb_['X'], rx=frb_['X']), g.expr('fy * 0.829 + ry * 0.559', fy=ffb_['Y'], ry=frb_['Y']), g.expr('fz * 0.829 + rz * 0.559', fz=ffb_['Z'], rz=frb_['Z']))
        ftrC = g.call(KS + ':LineTraceSingle', Start=g.loc(), End=g.vadd(g.loc(), g.vmul(ffv_, fplen_)), TraceChannel='TraceTypeQuery1', bTraceComplex=True, DrawDebugType='None', bIgnoreSelf=True)
        ftrL = g.call(KS + ':LineTraceSingle', Start=g.loc(), End=g.vadd(g.loc(), g.vmul(g.vnorm(fdL_), fplen_s_)), TraceChannel='TraceTypeQuery1', bTraceComplex=True, DrawDebugType='None', bIgnoreSelf=True)
        ftrR = g.call(KS + ':LineTraceSingle', Start=g.loc(), End=g.vadd(g.loc(), g.vmul(g.vnorm(fdR_), fplen_s_)), TraceChannel='TraceTypeQuery1', bTraceComplex=True, DrawDebugType='None', bIgnoreSelf=True)
        ftrD = g.call(KS + ':LineTraceSingle', Start=g.loc(), End=g.vsub(g.loc(), g.vec(0.0, 0.0, 240.0)), TraceChannel='TraceTypeQuery1', bTraceComplex=True, DrawDebugType='None', bIgnoreSelf=True)
        fhbC = g.pure(GS + ':BreakHitResult', Hit=ftrC['OutHit']); fhbL = g.pure(GS + ':BreakHitResult', Hit=ftrL['OutHit']); fhbR = g.pure(GS + ':BreakHitResult', Hit=ftrR['OutHit']); fhbD = g.pure(GS + ':BreakHitResult', Hit=ftrD['OutHit'])
        fnd_ = lambda tr_, hb_: g.pure(KM + ':BooleanAND', A=tr_['ReturnValue'], B=g.pure(KM + ':Not_PreBool', A=g.pure(KM + ':EqualEqual_ObjectObject', A=hb_['HitActor'], B=pawn)))
        fokC_ = fnd_(ftrC, fhbC)
        fdC_ = g.pure(KM + ':SelectFloat', A=g.vdist(g.loc(), fhbC['Location']), B=fplen_, bPickA=fokC_)
        fdLv_ = g.pure(KM + ':SelectFloat', A=g.vdist(g.loc(), fhbL['Location']), B=fplen_s_, bPickA=fnd_(ftrL, fhbL))
        fdRv_ = g.pure(KM + ':SelectFloat', A=g.vdist(g.loc(), fhbR['Location']), B=fplen_s_, bPickA=fnd_(ftrR, fhbR))
        f_astr_ = g.pure(KM + ':FMax', A=g.pure(KM + ':FClamp', Value=g.expr('(p - d) / max(1.0, p - 130.0)', p=fplen_, d=fdC_), Min=0.0, Max=1.0), B=g.pure(KM + ':FClamp', Value=g.expr('(p - min(l, r)) / max(1.0, p - 120.0)', p=fplen_s_, l=fdLv_, r=fdRv_), Min=0.0, Max=1.0))
        f_ayaw_ = g.pure(KM + ':SelectFloat', A=1.0, B=-1.0, bPickA=g.expr('r >= l', r=fdRv_, l=fdLv_))
        f_apit_ = g.pure(KM + ':SelectFloat', A=g.pure(KM + ':FClamp', Value=g.expr('(220.0 - d) / 140.0', d=g.vdist(g.loc(), fhbD['Location'])), Min=0.0, Max=1.0), B=0.0, bPickA=fnd_(ftrD, fhbD))
        dt4_ = g.expr('t * 8.0', t=fdt31_)
        g.set('AvoidStrF', g.pure(KM + ':FInterpTo', Current=g.get('AvoidStrF'), Target=f_astr_, DeltaTime=dt4_, InterpSpeed=4.0))
        g.set('AvoidYawF', g.pure(KM + ':FInterpTo', Current=g.get('AvoidYawF'), Target=f_ayaw_, DeltaTime=dt4_, InterpSpeed=3.2))
        g.set('AvoidPitchF', g.pure(KM + ':FInterpTo', Current=g.get('AvoidPitchF'), Target=f_apit_, DeltaTime=dt4_, InterpSpeed=3.2))
        g.set('WallHit27', fokC_); g.set('WallDist27', fdC_); g.set('WallNorm27', fhbC['Normal'])
        g.IF(g.expr('ok && (d < 280.0)', ok=fokC_, d=fdC_), lambda: (g.set('Goal', fcz25(g.vadd(fhbC['Location'], g.vmul(fhbC['Normal'], 560.0)), 140.0)), g.set('NextGoal', g.expr('Now + 4.0'))))
    g.IF(g.expr('(dd <= 2800.0) && (m == 0)', dd=d, m=g.pure(KM + ':Percent_IntInt', A=g.get('TickN27'), B=8)), fish_probe27)
    g.IF(g.expr('dd > 2800.0', dd=d), lambda: g.set('WallHit27', False))
    floc_cur25_ = g.brk(g.loc())
    surf_c_f25_ = g.pure(KM + ':FClamp', Value=g.expr('(z - (w - 140.0)) / 70.0', z=floc_cur25_['Z'], w=g.get('WaterZF')), Min=0.0, Max=1.0)
    def steer_non_giant13():
        g.IF(g.get('ShSc75'), scatter_shark75, lambda: g.IF(g.expr('dd < FleeDist', dd=d), scatter, lambda: g.IF(sv45, follow45, lambda: g.IF(g.expr('(Now >= NextGoal) || (gd < 220.0)', gd=g.vdist(g.get('Goal'), g.loc())), wander))))
        cur_f = g.pure(KM + ':BreakRotator', InRot=g.pure('/Script/Engine.Actor:K2_GetActorRotation'))
        wf_ = g.pure(KM + ':BreakRotator', InRot=g.pure(KM + ':Conv_VectorToRotator', InVec=g.vsub(g.get('Goal'), g.loc())))
        dy_f0 = g.pure(KM + ':NormalizeAxis', Angle=g.expr('a - b', a=wf_['Yaw'], b=cur_f['Yaw']))
        dy_f = g.expr('d * (1.0 - 0.92 * AvoidStrF) + AvoidYawF * AvoidStrF * 110.0', d=dy_f0)
        fl_f = b2f(g, g.expr('(dd < FleeDist) || ShSc75', dd=d))
        ymx_ = g.expr('MaxYawF * (1.0 + 0.45 * fl + 1.15 * AvoidStrF)', fl=fl_f)
        ycmd_ = g.pure(KM + ':FClamp', Value=g.expr('dy * 1.25', dy=dy_f), Min=g.expr('0.0 - m', m=ymx_), Max=ymx_)
        g.set('YawVelF', g.pure(KM + ':FInterpTo', Current=g.get('YawVelF'), Target=ycmd_, DeltaTime=fdt31_, InterpSpeed=g.expr('2.2 + 2.4 * AvoidStrF')))
        # R25 #04: Smooth downward surface-ceiling steering above WaterZF - 140 cm (overrides seabed upward pitch near surface!)
        pmax_f25_ = g.expr('24.0 * (1.0 - s)', s=surf_c_f25_)
        tp_f = g.pure(KM + ':FClamp', Value=g.expr('p + AvoidPitchF * 24.0 * (1.0 - s) - s * 32.0', p=wf_['Pitch'], s=surf_c_f25_), Min=-28.0, Max=pmax_f25_)
        g.set('PitchVelF', g.pure(KM + ':FInterpTo', Current=g.get('PitchVelF'), Target=g.pure(KM + ':FClamp', Value=g.expr('(t - c) * (1.2 + 2.2 * s)', t=tp_f, c=cur_f['Pitch'], s=surf_c_f25_), Min=-38.0, Max=24.0), DeltaTime=fdt31_, InterpSpeed=g.expr('2.4 + 3.6 * s', s=surf_c_f25_)))
        g.set('BankF', g.pure(KM + ':FInterpTo', Current=g.get('BankF'), Target=g.pure(KM + ':FClamp', Value=g.expr('YawVelF * 0.48'), Min=-24.0, Max=24.0), DeltaTime=fdt31_, InterpSpeed=2.6))
        nr = g.pure(KM + ':MakeRotator', Roll=g.get('BankF'), Pitch=g.pure(KM + ':FClamp', Value=g.expr('c + PitchVelF * t', c=cur_f['Pitch'], t=fdt31_), Min=-28.0, Max=pmax_f25_), Yaw=g.expr('c + YawVelF * t', c=cur_f['Yaw'], t=fdt31_))
        g.call('/Script/Engine.Actor:K2_SetActorRotation', NewRotation=nr, bTeleportPhysics=False)
        g.set('Radius', g.pure(KM + ':FInterpTo', Current=g.get('Radius'), Target=g.expr('600.0 + 400.0 * f', f=fl_f), DeltaTime=fdt31_, InterpSpeed=1.6))
        g.set('FishBendF', g.pure(KM + ':FInterpTo', Current=g.get('FishBendF'), Target=g.pure(KM + ':FClamp', Value=g.expr('YawVelF / max(MaxYawF, 18.0)'), Min=-1.0, Max=1.0), DeltaTime=fdt31_, InterpSpeed=4.5))
    def giant_flex23():
        # R23+R24+R25: Colossal Ocean Giants glide smoothly with living sinusoidal wave, avoid walls, and stay strictly underwater!
        cur_g = g.pure(KM + ':BreakRotator', InRot=g.pure('/Script/Engine.Actor:K2_GetActorRotation'))
        surf_c_g25_ = g.pure(KM + ':FClamp', Value=g.expr('(z - (w - 220.0)) / 80.0', z=floc_cur25_['Z'], w=g.get('WaterZF')), Min=0.0, Max=1.0)
        pmax_g25_ = g.expr('14.0 * (1.0 - s)', s=surf_c_g25_)
        g.IF(g.expr('(AvoidStrF > 0.10) || (s > 0.01)', s=surf_c_g25_), lambda: g.call('/Script/Engine.Actor:K2_SetActorRotation', NewRotation=g.pure(KM + ':MakeRotator', Roll=0.0, Pitch=g.pure(KM + ':FClamp', Value=g.expr('c + (AvoidPitchF * 12.0 * (1.0 - s) - s * 18.0) * t', c=cur_g['Pitch'], s=surf_c_g25_, t=fdt31_), Min=-14.0, Max=pmax_g25_), Yaw=g.expr('c + AvoidYawF * AvoidStrF * 22.0 * t', c=cur_g['Yaw'], t=fdt31_)), bTeleportPhysics=False))
        g.set('FishBendF', g.expr('0.22 * sin(Now * 0.72)'))
    # R30 (#00282) + R31 (00296 perf): Skip off-range non-giant fish steering/movement beyond 4800cm underwater visibility!
    def fish_active31():
        g.IF(g.expr('(EcoKind < 16) || (EcoKind > 17)'), steer_non_giant13, giant_flex23)
        def fish_vis27():
            g.call('/Script/Engine.MeshComponent:SetScalarParameterValueOnMaterials', self=g.get('Mesh'), ParameterName='FishBend', ParameterValue=g.pure(KM + ':SelectFloat', A=g.expr('FishBendF * 0.35'), B=g.get('FishBendF'), bPickA=g.expr('EcoKind == 18')))
            g.call('/Script/Engine.MeshComponent:SetScalarParameterValueOnMaterials', self=g.get('Mesh'), ParameterName='FishSwimK', ParameterValue=g.expr('0.95 + 1.35 * (Radius - 600.0) / 400.0'))
            g.call('/Script/Engine.SkeletalMeshComponent:SetPlayRate', self=g.get('Mesh'), Rate=g.pure(KM + ':SelectFloat', A=0.85, B=g.pure(KM + ':SelectFloat', A=1.10, B=g.expr('0.85 + 1.85 * (Radius - 600.0) / 400.0'), bPickA=g.expr('(EcoKind >= 16) && (EcoKind <= 17)')), bPickA=g.expr('EcoKind == 18')))
        g.IF(g.expr('(dd <= 2600.0) && (m == 0)', dd=d, m=g.pure(KM + ':Percent_IntInt', A=g.get('TickN27'), B=3)), fish_vis27)
        sp = g.expr('SpeedCmS * (1.0 + 2.5 * (Radius - 600.0) / 400.0) * (1.0 + 1.5 * c) * t', t=fdt31_, c=g.expr('min(1.0, gd / 240.0) * v', gd=g.vdist(g.get('Goal'), g.loc()), v=b2f(g, g.pure(KS + ':IsValid', Object=g.get('School')))))   # fix45b + R23 smooth catch-up
        fmvd_ = g.vmul(g.pure('/Script/Engine.Actor:GetActorForwardVector'), sp)
        def fslide_():
            fsn_ = g.get('WallNorm27')
            fsl_ = g.vsub(fmvd_, g.vmul(fsn_, g.pure(KM + ':FMin', A=g.vdot(fmvd_, fsn_), B=0.0)))
            g.call('/Script/Engine.Actor:K2_AddActorWorldOffset', DeltaLocation=g.vadd(fsl_, g.vmul(fsn_, g.expr('65.0 * t', t=fdt31_))), bSweep=False, bTeleport=False)
        g.IF(g.expr('WallHit27 && (WallDist27 < 175.0)'), fslide_, lambda: g.call('/Script/Engine.Actor:K2_AddActorWorldOffset', DeltaLocation=fmvd_, bSweep=False, bTeleport=False))
        # R25 #04: Hard underwater ceiling clamp — ZERO fish, tuna, dolphin, or giant can ever leave the water!
        fpost25_ = g.brk(g.loc())
        fceil25_ = g.pure(KM + ':SelectFloat', A=g.expr('WaterZF - 140.0'), B=g.expr('WaterZF - 70.0'), bPickA=g.expr('(EcoKind >= 16) && (EcoKind <= 18)'))
        def fclamp_surf25_():
            g.call('/Script/Engine.Actor:K2_SetActorLocation', NewLocation=g.vec(fpost25_['X'], fpost25_['Y'], fceil25_), bSweep=False, bTeleport=False)
            g.set('PitchVelF', g.pure(KM + ':FMin', A=g.get('PitchVelF'), B=0.0))
            fr_cl25_ = g.pure(KM + ':BreakRotator', InRot=g.pure('/Script/Engine.Actor:K2_GetActorRotation'))
            g.IF(g.expr('p > 0.0', p=fr_cl25_['Pitch']), lambda: g.call('/Script/Engine.Actor:K2_SetActorRotation', NewRotation=g.pure(KM + ':MakeRotator', Roll=fr_cl25_['Roll'], Pitch=0.0, Yaw=fr_cl25_['Yaw']), bTeleportPhysics=False))
        g.IF(g.expr('z > c', z=fpost25_['Z'], c=fceil25_), fclamp_surf25_)
    g.IF(g.expr('(dd <= 3800.0) || ((EcoKind >= 16) && (EcoKind <= 18))', dd=d), fish_active31)
    BEL.compile_blueprint(Fbp); log('Fish errors', errors(Fbp))
    try:   # fishopt + R31 (00296 FPS): 30 Hz actor tick on BP_Fish (saves massive CPU on dense maps like CaliforniaBeach!)
        _cdo = unreal.get_default_object(Fbp.generated_class()); _tk = _cdo.get_editor_property('primary_actor_tick'); _tk.set_editor_property('tick_interval', 0.033); _cdo.set_editor_property('primary_actor_tick', _tk)
        log('fishopt actor tick', _cdo.get_editor_property('primary_actor_tick').get_editor_property('tick_interval'))
    except Exception as _e: log('fishopt actor tick ERR', _e)

    # fix45 fish: BP_FishSchool (placed by levels/fish_build.py); HUD ApplyFish spawns / despawns its members live
    g = fs_spawn
    def sp45_():
        g.set('Spawned', True)
        def one45(k):
            ru = g.brk(g.pure(KM + ':RandomUnitVector')); lb = g.brk(g.loc())
            zz = g.pure(KM + ':RandomFloatInRange', Min=g.get('ZLo'), Max=g.get('ZHi'))
            p_ = g.vec(g.expr('x + r * u', x=lb['X'], r=g.get('Radius'), u=ru['X']), g.expr('y + r * v', y=lb['Y'], r=g.get('Radius'), v=ru['Y']), g.pure(KM + ':FMin', A=g.expr('z + h', z=lb['Z'], h=zz), B=g.expr('WaterZFS - 100.0')))
            def crit45():
                cb, ct = spawn(g, Cc, p_); cc = g.cast(cb['ReturnValue'], Cc, 'Actor', unreal.Actor)
                g.oset(g.castout(cc), 'Kind', g.expr('Species - 100'), CP('BP_Critter'))
                g.oset(g.castout(cc), 'SizeMul', g.get('SizeMul'), CP('BP_Critter')); g.oset(g.castout(cc), 'Glow', g.get('Glow'), CP('BP_Critter'))   # fix45b fish
                fa = finish(g, cb, ct); g.call(KA + ':Array_Add', TargetArray=g.get('Members'), NewItem=fa['ReturnValue'])
            def fish45():
                fb, ft = spawn(g, Fc, p_); fc = g.cast(fb['ReturnValue'], Fc, 'Actor', unreal.Actor)
                g.oset(g.castout(fc), 'Species', g.get('Species'), CP('BP_Fish'))
                g.oset(g.castout(fc), 'School', g.pure('/Script/Engine.ActorComponent:GetOwner', self=g.get('Root')), CP('BP_Fish'))   # fix45b fish
                g.oset(g.castout(fc), 'Offs', g.vsub(p_, g.loc()), CP('BP_Fish'))
                fa = finish(g, fb, ft); g.call(KA + ':Array_Add', TargetArray=g.get('Members'), NewItem=fa['ReturnValue'])
            g.IF(g.expr('Species >= 100'), crit45, fish45)
        g.FOR(1, g.get('Count'), one45)
    g.IF(g.pure(KM + ':Not_PreBool', A=g.get('Spawned')), sp45_)
    g = fs_desp
    def ds45_():
        g.FOREACH(g.get('Members'), lambda el, i: g.IF(g.pure(KS + ':IsValid', Object=el), lambda: g.call('/Script/Engine.Actor:K2_DestroyActor', self=el)))
        g.call(KA + ':Array_Clear', TargetArray=g.get('Members')); g.set('Spawned', False)
    g.IF(g.get('Spawned'), ds45_)
    g = evg(FSbp); g.event('ReceiveBeginPlay'); g.set('Home', g.loc()); g.set('Goal', g.loc())   # fix45b fish + R25 underwater ceiling
    gmc_fs_ = g.cast(g.pure(GS + ':GetGameMode'), GMc, 'Actor', unreal.Actor)
    g.set('WaterZFS', g.oget(g.castout(gmc_fs_), 'WaterSurfaceZ', GCP))
    fsh_b_ = g.brk(g.get('Home'))
    g.set('Home', g.vec(fsh_b_['X'], fsh_b_['Y'], g.pure(KM + ':FMin', A=fsh_b_['Z'], B=g.expr('WaterZFS - 140.0'))))
    g.set('Goal', g.get('Home'))
    g = evg(FSbp); ev45 = g.event('ReceiveTick')
    def swim45():
        def fscz25(v_vec, margin=140.0):
            vb_ = g.brk(v_vec)
            return g.vec(vb_['X'], vb_['Y'], g.pure(KM + ':FMin', A=vb_['Z'], B=g.expr('WaterZFS - %s' % margin)))
        def regoal45():
            ru = g.brk(g.pure(KM + ':RandomUnitVector'))
            g.set('Goal', fscz25(g.vadd(g.get('Home'), g.vmul(g.vec(ru['X'], ru['Y'], g.expr('z * 0.16', z=ru['Z'])), g.expr('r * f', r=g.get('SwimR'), f=g.pure(KM + ':RandomFloatInRange', Min=0.65, Max=1.75)))), 140.0))
            g.set('NextGoal', g.expr('n + 14.0 + 18.0 * r', n=g.now(), r=g.pure(KM + ':RandomFloat')))
        g.IF(g.expr('(gd < 120.0) || (n >= NextGoal)', gd=g.vdist(g.get('Goal'), g.loc()), n=g.now()), regoal45)
        fs_dir_ = g.vnorm(g.vsub(g.get('Goal'), g.loc()))
        fs_tr_ = g.call(KS + ':LineTraceSingle', Start=g.loc(), End=g.vadd(g.loc(), g.vmul(fs_dir_, 380.0)), TraceChannel='TraceTypeQuery1', bTraceComplex=True, DrawDebugType='None', bIgnoreSelf=True)
        fs_hb_ = g.pure(GS + ':BreakHitResult', Hit=fs_tr_['OutHit'])
        g.IF(fs_tr_['ReturnValue'],
             lambda: (g.set('Goal', fscz25(g.vadd(g.loc(), g.vmul(fs_hb_['Normal'], 520.0)), 140.0)), g.set('NextGoal', g.expr('n + 6.0', n=g.now()))),
             lambda: g.call('/Script/Engine.Actor:K2_AddActorWorldOffset', DeltaLocation=g.vmul(fs_dir_, g.expr('SwimSpd * t', t=ev45['DeltaSeconds'])), bSweep=False, bTeleport=False))
        fsp25_ = g.brk(g.loc())
        g.IF(g.expr('z > (WaterZFS - 100.0)', z=fsp25_['Z']), lambda: g.call('/Script/Engine.Actor:K2_SetActorLocation', NewLocation=g.vec(fsp25_['X'], fsp25_['Y'], g.expr('WaterZFS - 100.0')), bSweep=False, bTeleport=False))
    g.IF(g.get('Spawned'), swim45)
    BEL.compile_blueprint(FSbp); log('FishSchool errors', errors(FSbp))
    try:   # v1.0.11 perf: 10 Hz actor tick on BP_FishSchool (saves 30x complex line traces on dense maps!)
        _fscdo = unreal.get_default_object(FSbp.generated_class()); _fstk = _fscdo.get_editor_property('primary_actor_tick'); _fstk.set_editor_property('tick_interval', 0.10); _fscdo.set_editor_property('primary_actor_tick', _fstk)
        log('fishschool actor tick', _fscdo.get_editor_property('primary_actor_tick').get_editor_property('tick_interval'))
    except Exception as _e: log('fishschool actor tick ERR', _e)
except Exception:
    log('FISH FAIL', traceback.format_exc())
# ============ 7b. Ambient life (rays / turtles / jellyfish) + blood clouds (presentation only)
try:
    cm_ = comp(Cbp, unreal.StaticMeshComponent, 'Mesh'); cm_.set_collision_enabled(unreal.CollisionEnabled.NO_COLLISION); cm_.set_editor_property('ld_max_draw_distance', 2800.0)   # no far-away life through the murk
    comp(BLbp, unreal.SceneComponent, 'Root')
    for nm_ in ('Puff', 'Cloud'):
        bc_ = comp(BLbp, unreal.StaticMeshComponent, nm_, 'Root')
        bc_.set_editor_property('static_mesh', A('/Engine/BasicShapes/Sphere'))
        bc_.set_editor_property('override_materials', [A('/Game/Shark/Critters/M_BloodCloud')])
        bc_.set_collision_enabled(unreal.CollisionEnabled.NO_COLLISION); bc_.set_editor_property('cast_shadow', False)
        bc_.set_editor_property('relative_scale3d', unreal.Vector(0.2, 0.2, 0.2))
    CM = '/Game/Shark/Critters/Meshes/'
    CO = '/Game/Shark/Critters/Orig/'; OM = lambda n: CO + n + '/StaticMeshes/' + n + '.' + n   # ORIGINAL game meshes (bigfish/*, smallfish/jelly_fish0*)
    MR, MR2, MMA, MT, MJ, MJ2 = OM('SM_Ray'), OM('SM_Ray2'), OM('SM_Manta'), OM('SM_Turtle'), OM('SM_Jelly'), OM('SM_Jelly2')
    g = evg(Cbp); g.event('ReceiveBeginPlay'); g.set('Home', g.loc()); g.set('Goal', g.loc())
    gmc_c25_ = g.cast(g.pure(GS + ':GetGameMode'), GMc, 'Actor', unreal.Actor)
    g.set('WaterZC', g.oget(g.castout(gmc_c25_), 'WaterSurfaceZ', GCP))
    chb25_ = g.brk(g.get('Home'))
    g.set('Home', g.vec(chb25_['X'], chb25_['Y'], g.pure(KM + ':FMin', A=chb25_['Z'], B=g.expr('WaterZC - 140.0'))))
    g.set('Goal', g.get('Home'))
    def setk(mesh, lo, hi, slo, shi, turn):
        def f():
            g.call('/Script/Engine.StaticMeshComponent:SetStaticMesh', self=g.get('Mesh'), NewMesh=mesh)
            g.set('Spd', g.pure(KM + ':RandomFloatInRange', Min=lo, Max=hi)); g.set('Turn', turn)
            sc_ = g.pure(KM + ':RandomFloatInRange', Min=slo, Max=shi)
            g.call('/Script/Engine.Actor:SetActorScale3D', NewScale3D=g.vec(sc_, sc_, sc_))
        return f
    # original def.txt: speed m/s and scale ranges -> ray 0.3 / 0.5-1.0, ray2 0.5 / 1.0-1.3, manta 0.3-0.5 / 0.8-1.1, turtle 0.3 / 1.3-2.0, jelly 0.01 / 2-2.5 and 1.0-1.2
    rk_ = g.pure(KM + ':RandomFloat')
    g.IF(g.expr('Kind == 0'), lambda: g.IF(g.expr('r < 0.4', r=rk_), setk(MR, 30.0, 30.0, 0.5, 1.0, 0.0), lambda: g.IF(g.expr('r < 0.7', r=rk_), setk(MR2, 50.0, 50.0, 1.0, 1.3, 0.0), setk(MMA, 30.0, 50.0, 0.8, 1.1, 0.0))), lambda: g.IF(g.expr('Kind == 1'), setk(MT, 30.0, 30.0, 1.3, 2.0, 0.0), lambda: g.IF(g.expr('r < 0.5', r=rk_), setk(MJ, 1.0, 1.0, 2.0, 2.5, 0.0), setk(MJ2, 1.0, 1.0, 1.0, 1.2, 0.0))))
    g.call('/Script/Engine.Actor:SetActorScale3D', NewScale3D=g.vmul(g.pure('/Script/Engine.Actor:GetActorScale3D'), g.get('SizeMul')))   # fix45b fish
    g.IF(g.expr('Glow > 0.0'), lambda: g.call('/Script/Engine.MeshComponent:SetScalarParameterValueOnMaterials', self=g.get('Mesh'), ParameterName='Ambient', ParameterValue=g.get('Glow')))
    g.call('/Script/Engine.Actor:K2_SetActorRotation', NewRotation=g.pure(KM + ':MakeRotator', Roll=0.0, Pitch=0.0, Yaw=g.pure(KM + ':RandomFloatInRange', Min=0.0, Max=360.0)), bTeleportPhysics=False)
    g = evg(Cbp); ev = g.event('ReceiveTick'); g.set('Now', g.now()); g.set('Dt', ev['DeltaSeconds'])
    pawn = g.pure(GS + ':GetPlayerPawn', PlayerIndex=0)
    sh_ = g.call(GS + ':GetActorOfClass', ActorClass=Sc.get_path_name())['ReturnValue']
    dp_ = g.vdist(g.loc(pawn), g.loc())
    # s20 fix: the old pure expression read the shark's location even when GetActorOfClass returned None (no shark yet on the load frame)
    # -> 'Accessed None ... CallFunc_GetActorOfClass_ReturnValue' in BP_Critter. Only read it behind an IsValid branch.
    g.set('ShD', 1000000.0)
    g.IF(g.pure(KS + ':IsValid', Object=sh_), lambda: g.set('ShD', g.vdist(g.loc(sh_), g.loc())))
    ds_ = g.get('ShD')
    def ccz25(v_vec, margin=140.0):
        vb_ = g.brk(v_vec)
        return g.vec(vb_['X'], vb_['Y'], g.pure(KM + ':FMin', A=vb_['Z'], B=g.expr('WaterZC - %s' % margin)))
    def wander(rad, zk, lo, hi):
        def f():
            ru = g.brk(g.pure(KM + ':RandomUnitVector'))
            g.set('Goal', ccz25(g.vadd(g.get('Home'), g.vmul(g.vec(ru['X'], ru['Y'], g.expr('z * k', z=ru['Z'], k=zk)), g.pure(KM + ':RandomFloatInRange', Min=0.2 * rad, Max=rad))), 140.0))
            g.set('NextGoal', g.expr('Now + a + b * r', a=lo, b=hi, r=g.pure(KM + ':RandomFloat'))); g.set('Flee', 0.0)
        return f
    def scat(src):
        def f():
            aw_ = g.vnorm(g.vsub(g.loc(), g.loc(src)))
            g.set('Goal', ccz25(g.vadd(g.loc(), g.vmul(g.vec(g.brk(aw_)['X'], g.brk(aw_)['Y'], g.expr('z * 0.3', z=g.brk(aw_)['Z'])), 1600.0)), 140.0))
            g.set('NextGoal', g.expr('Now + 3.5')); g.set('Flee', 1.0)
        return f
    def swimmer():
        # R23+R24+R25: Wide graceful soaring arcs + smooth wing-banking + 3-whisker terrain avoidance + strict underwater ceiling!
        g.IF(g.expr('d < 500.0', d=dp_), scat(pawn), lambda: g.IF(g.expr('d < 1400.0', d=ds_), scat(sh_), lambda: g.IF(g.expr('(Now >= NextGoal) || (gd < 240.0)', gd=g.vdist(g.get('Goal'), g.loc())), wander(1400.0, 0.14, 8.0, 10.0))))
        crot_ = g.pure('/Script/Engine.Actor:K2_GetActorRotation')
        cur_c = g.pure(KM + ':BreakRotator', InRot=crot_)
        cfv_ = g.pure(KM + ':GetForwardVector', InRot=crot_); crv_ = g.pure(KM + ':GetRightVector', InRot=crot_)
        cfb_ = g.brk(cfv_); crb_ = g.brk(crv_)
        cdL_ = g.vec(g.expr('fx * 0.819 - rx * 0.574', fx=cfb_['X'], rx=crb_['X']), g.expr('fy * 0.819 - ry * 0.574', fy=cfb_['Y'], ry=crb_['Y']), g.expr('fz * 0.819 - rz * 0.574', fz=cfb_['Z'], rz=crb_['Z']))
        cdR_ = g.vec(g.expr('fx * 0.819 + rx * 0.574', fx=cfb_['X'], rx=crb_['X']), g.expr('fy * 0.819 + ry * 0.574', fy=cfb_['Y'], ry=crb_['Y']), g.expr('fz * 0.819 + rz * 0.574', fz=cfb_['Z'], rz=crb_['Z']))
        ctrC = g.call(KS + ':LineTraceSingle', Start=g.loc(), End=g.vadd(g.loc(), g.vmul(cfv_, 420.0)), TraceChannel='TraceTypeQuery1', bTraceComplex=True, DrawDebugType='None', bIgnoreSelf=True)
        ctrL = g.call(KS + ':LineTraceSingle', Start=g.loc(), End=g.vadd(g.loc(), g.vmul(g.vnorm(cdL_), 340.0)), TraceChannel='TraceTypeQuery1', bTraceComplex=True, DrawDebugType='None', bIgnoreSelf=True)
        ctrR = g.call(KS + ':LineTraceSingle', Start=g.loc(), End=g.vadd(g.loc(), g.vmul(g.vnorm(cdR_), 340.0)), TraceChannel='TraceTypeQuery1', bTraceComplex=True, DrawDebugType='None', bIgnoreSelf=True)
        ctrD = g.call(KS + ':LineTraceSingle', Start=g.loc(), End=g.vsub(g.loc(), g.vec(0.0, 0.0, 200.0)), TraceChannel='TraceTypeQuery1', bTraceComplex=True, DrawDebugType='None', bIgnoreSelf=True)
        chbC = g.pure(GS + ':BreakHitResult', Hit=ctrC['OutHit']); chbL = g.pure(GS + ':BreakHitResult', Hit=ctrL['OutHit']); chbR = g.pure(GS + ':BreakHitResult', Hit=ctrR['OutHit']); chbD = g.pure(GS + ':BreakHitResult', Hit=ctrD['OutHit'])
        cnd_ = lambda tr_, hb_: g.pure(KM + ':BooleanAND', A=tr_['ReturnValue'], B=g.pure(KM + ':Not_PreBool', A=g.pure(KM + ':EqualEqual_ObjectObject', A=hb_['HitActor'], B=pawn)))
        cokC_ = cnd_(ctrC, chbC)
        cdC_ = g.pure(KM + ':SelectFloat', A=g.vdist(g.loc(), chbC['Location']), B=420.0, bPickA=cokC_)
        cdLv_ = g.pure(KM + ':SelectFloat', A=g.vdist(g.loc(), chbL['Location']), B=340.0, bPickA=cnd_(ctrL, chbL))
        cdRv_ = g.pure(KM + ':SelectFloat', A=g.vdist(g.loc(), chbR['Location']), B=340.0, bPickA=cnd_(ctrR, chbR))
        c_astr_ = g.pure(KM + ':FMax', A=g.pure(KM + ':FClamp', Value=g.expr('(420.0 - d) / 280.0', d=cdC_), Min=0.0, Max=1.0), B=g.pure(KM + ':FClamp', Value=g.expr('(340.0 - min(l, r)) / 220.0', l=cdLv_, r=cdRv_), Min=0.0, Max=1.0))
        g.set('AvoidStrC', g.pure(KM + ':FInterpTo', Current=g.get('AvoidStrC'), Target=c_astr_, DeltaTime=g.get('Dt'), InterpSpeed=3.6))
        g.set('AvoidYawC', g.pure(KM + ':FInterpTo', Current=g.get('AvoidYawC'), Target=g.pure(KM + ':SelectFloat', A=1.0, B=-1.0, bPickA=g.expr('r >= l', r=cdRv_, l=cdLv_)), DeltaTime=g.get('Dt'), InterpSpeed=2.8))
        g.set('AvoidPitchC', g.pure(KM + ':FInterpTo', Current=g.get('AvoidPitchC'), Target=g.pure(KM + ':SelectFloat', A=g.pure(KM + ':FClamp', Value=g.expr('(180.0 - d) / 120.0', d=g.vdist(g.loc(), chbD['Location'])), Min=0.0, Max=1.0), B=0.0, bPickA=cnd_(ctrD, chbD)), DeltaTime=g.get('Dt'), InterpSpeed=2.8))
        g.IF(g.expr('ok && (d < 240.0)', ok=cokC_, d=cdC_), lambda: (g.set('Goal', ccz25(g.vadd(chbC['Location'], g.vmul(chbC['Normal'], 500.0)), 140.0)), g.set('NextGoal', g.expr('Now + 4.0'))))
        wr_ = g.pure(KM + ':BreakRotator', InRot=g.pure(KM + ':Conv_VectorToRotator', InVec=g.vsub(g.get('Goal'), g.loc())))
        dy_c0 = g.pure(KM + ':NormalizeAxis', Angle=g.expr('a - b', a=wr_['Yaw'], b=cur_c['Yaw']))
        dy_c = g.expr('d * (1.0 - 0.90 * AvoidStrC) + AvoidYawC * AvoidStrC * 95.0', d=dy_c0)
        ymx_c = g.expr('18.0 + 16.0 * Flee + 24.0 * AvoidStrC')
        ycmd_c = g.pure(KM + ':FClamp', Value=g.expr('dy * 0.95', dy=dy_c), Min=g.expr('0.0 - m', m=ymx_c), Max=ymx_c)
        g.set('YawVelC', g.pure(KM + ':FInterpTo', Current=g.get('YawVelC'), Target=ycmd_c, DeltaTime=g.get('Dt'), InterpSpeed=g.expr('1.8 + 1.8 * AvoidStrC')))
        g.set('BankC', g.pure(KM + ':FInterpTo', Current=g.get('BankC'), Target=g.pure(KM + ':FClamp', Value=g.expr('YawVelC * 0.65'), Min=-24.0, Max=24.0), DeltaTime=g.get('Dt'), InterpSpeed=2.0))
        cloc_cur25_ = g.brk(g.loc())
        surf_c_c25_ = g.pure(KM + ':FClamp', Value=g.expr('(z - (w - 140.0)) / 70.0', z=cloc_cur25_['Z'], w=g.get('WaterZC')), Min=0.0, Max=1.0)
        pmax_c25_ = g.expr('22.0 * (1.0 - s)', s=surf_c_c25_)
        tp_c25_ = g.pure(KM + ':FClamp', Value=g.expr('p + AvoidPitchC * 20.0 * (1.0 - s) - s * 30.0', p=wr_['Pitch'], s=surf_c_c25_), Min=-26.0, Max=pmax_c25_)
        np_c = g.pure(KM + ':FClamp', Value=g.pure(KM + ':FInterpTo', Current=cur_c['Pitch'], Target=tp_c25_, DeltaTime=g.get('Dt'), InterpSpeed=g.expr('1.8 + 3.6 * s', s=surf_c_c25_)), Min=-26.0, Max=pmax_c25_)
        nr_ = g.pure(KM + ':MakeRotator', Roll=g.get('BankC'), Pitch=np_c, Yaw=g.expr('c + YawVelC * Dt', c=cur_c['Yaw']))
        g.call('/Script/Engine.Actor:K2_SetActorRotation', NewRotation=nr_, bTeleportPhysics=False)
        g.set('Turn', g.pure(KM + ':FInterpTo', Current=g.get('Turn'), Target=g.get('Flee'), DeltaTime=g.get('Dt'), InterpSpeed=1.5))   # Turn = smoothed flee factor
        cmvd_ = g.vmul(g.pure('/Script/Engine.Actor:GetActorForwardVector'), g.expr('Spd * (1.0 + 1.6 * Turn) * Dt'))
        def cslide_():
            csn_ = chbC['Normal']
            csl_ = g.vsub(cmvd_, g.vmul(csn_, g.pure(KM + ':FMin', A=g.vdot(cmvd_, csn_), B=0.0)))
            g.call('/Script/Engine.Actor:K2_AddActorWorldOffset', DeltaLocation=g.vadd(csl_, g.vmul(csn_, g.expr('45.0 * Dt'))), bSweep=False, bTeleport=False)
        g.IF(g.expr('ok && (d < 150.0)', ok=cokC_, d=cdC_), cslide_, lambda: g.call('/Script/Engine.Actor:K2_AddActorWorldOffset', DeltaLocation=cmvd_, bSweep=False, bTeleport=False))
        cpost25_ = g.brk(g.loc())
        def cclamp_surf25_():
            g.call('/Script/Engine.Actor:K2_SetActorLocation', NewLocation=g.vec(cpost25_['X'], cpost25_['Y'], g.expr('WaterZC - 70.0')), bSweep=False, bTeleport=False)
            cr_cl25_ = g.pure(KM + ':BreakRotator', InRot=g.pure('/Script/Engine.Actor:K2_GetActorRotation'))
            g.IF(g.expr('p > 0.0', p=cr_cl25_['Pitch']), lambda: g.call('/Script/Engine.Actor:K2_SetActorRotation', NewRotation=g.pure(KM + ':MakeRotator', Roll=cr_cl25_['Roll'], Pitch=0.0, Yaw=cr_cl25_['Yaw']), bTeleportPhysics=False))
        g.IF(g.expr('z > (WaterZC - 70.0)', z=cpost25_['Z']), cclamp_surf25_)
    def jelly():
        g.IF(g.expr('Now >= NextGoal'), wander(300.0, 0.5, 10.0, 10.0))
        jdir_ = g.vnorm(g.vsub(g.get('Goal'), g.loc()))
        jtr_ = g.call(KS + ':LineTraceSingle', Start=g.loc(), End=g.vadd(g.loc(), g.vmul(jdir_, 180.0)), TraceChannel='TraceTypeQuery1', bTraceComplex=True, DrawDebugType='None', bIgnoreSelf=True)
        jhb_ = g.pure(GS + ':BreakHitResult', Hit=jtr_['OutHit'])
        g.IF(jtr_['ReturnValue'],
             lambda: (g.set('Goal', ccz25(g.vadd(g.loc(), g.vmul(jhb_['Normal'], 260.0)), 140.0)), g.set('NextGoal', g.expr('Now + 6.0'))),
             lambda: g.call('/Script/Engine.Actor:K2_AddActorWorldOffset', DeltaLocation=g.vadd(g.vmul(jdir_, g.expr('Spd * Dt')), g.vec(0.0, 0.0, g.expr('(6.0 * (0.5 + 0.5 * sin(Now * 2.1 + Spd)) * (0.5 + 0.5 * sin(Now * 2.1 + Spd)) - 1.2) * Dt'))), bSweep=False, bTeleport=False))
        jpost25_ = g.brk(g.loc())
        g.IF(g.expr('z > (WaterZC - 70.0)', z=jpost25_['Z']), lambda: g.call('/Script/Engine.Actor:K2_SetActorLocation', NewLocation=g.vec(jpost25_['X'], jpost25_['Y'], g.expr('WaterZC - 70.0')), bSweep=False, bTeleport=False))
    g.IF(g.expr('d <= 4000.0', d=dp_), lambda: g.IF(g.expr('Kind == 2'), jelly, swimmer))
    BEL.compile_blueprint(Cbp); log('Critter errors', errors(Cbp))
    try:   # R31 (00296 FPS): 30 Hz actor tick on BP_Critter (cuts complex raycast CPU on dense maps!)
        _ccdo = unreal.get_default_object(Cbp.generated_class()); _ctk = _ccdo.get_editor_property('primary_actor_tick'); _ctk.set_editor_property('tick_interval', 0.033); _ccdo.set_editor_property('primary_actor_tick', _ctk)
    except Exception as _e: log('critter tick ERR', _e)
    g = evg(BLbp); g.event('ReceiveBeginPlay'); g.set('T0', g.now())
    g = evg(BLbp); ev = g.event('ReceiveTick')
    a_ = g.expr('n - T0', n=g.now())
    EX = lambda k: g.pure(KM + ':Exp', A=g.expr('0.0 - k * a', k=k, a=a_))
    ps_ = g.expr('Big * (0.25 + 1.6 * (1.0 - e))', e=EX(7.0))
    cs_ = g.expr('Big * (0.5 + 3.6 * (1.0 - e))', e=EX(0.45))
    g.call('/Script/Engine.SceneComponent:SetRelativeScale3D', self=g.get('Puff'), NewScale3D=g.vec(ps_, ps_, ps_))
    g.call('/Script/Engine.SceneComponent:SetRelativeScale3D', self=g.get('Cloud'), NewScale3D=g.vec(cs_, g.expr('c * 0.85', c=cs_), g.expr('c * 0.7', c=cs_)))
    g.call('/Script/Engine.MeshComponent:SetScalarParameterValueOnMaterials', self=g.get('Puff'), ParameterName='Density', ParameterValue=g.expr('1.6 * e', e=EX(1.5)))
    g.call('/Script/Engine.MeshComponent:SetScalarParameterValueOnMaterials', self=g.get('Cloud'), ParameterName='Density', ParameterValue=g.expr('1.0 * min(1.0, a * 2.5) * e', a=a_, e=EX(0.17)))
    g.call('/Script/Engine.Actor:K2_AddActorWorldOffset', DeltaLocation=g.vec(0.0, 0.0, g.expr('7.0 * d', d=ev['DeltaSeconds'])), bSweep=False, bTeleport=False)
    g.IF(g.expr('a > 16.0', a=a_), lambda: g.call('/Script/Engine.Actor:K2_DestroyActor'))
    BEL.compile_blueprint(BLbp); log('Blood errors', errors(BLbp))
except Exception:
    log('CRITTER FAIL', traceback.format_exc())

# ============ 7. HUD + menus (AHUD canvas, original 1024x768 layouts scaled to the viewport)
HCP = CP('BP_SharkHUD'); HUDP = '/Script/Engine.HUD'
LC = BEL.get_struct_type(unreal.LinearColor.static_struct())
TX = OBJ(unreal.Texture2D)
for n_, t_, d_ in [('TxCX', R, '0'), ('TxW', R, '0'), ('TxK', R, '1'), ('TxChars', ARR(S), ''), ('PendingBtn', I, '-1'), ('HelpTopic', I, '0'), ('DebriefLines', ARR(S), ''), ('MapIdx', I, '1'), ('MapLevels', ARR(S), ''),
                   ('OX', R, '0'), ('OY', R, '0'), ('VW', R, '1024'), ('VH', R, '768'), ('EqCat', ARR(I), ''), ('EqName', ARR(S), ''), ('EqDesc', ARR(S), ''),
                   ('EqIcon', ARR(TX), ''), ('EqVal', ARR(I), ''), ('EqO2', ARR(R), ''), ('EqSpd', ARR(R), ''), ('EqSlot', ARR(I), ''), ('EqSel', ARR(I), ''),
                   ('EqTab', I, '0'), ('EqHover', I, '-1'), ('CredT0', R, '0'), ('CredTex', TX, ''), ('SelTex', TX, ''), ('SpKey', ARR(S), ''), ('SpIcon', ARR(TX), ''),
                   ('BossTex', TX, ''), ('EqI', I, '0'), ('MenuP', ARR(V), ''), ('MenuL', ARR(R), ''), ('MenuTot', R, '0'), ('MIdx', I, '0'), ('MIdx2', I, '0'),
                   ('PaIdx', I, '0'), ('PaPrev', I, '-1'), ('PaShown', B, 'false'), ('PaName', ARR(S), ''), ('PaLat', ARR(S), ''), ('PaDesc', ARR(S), ''), ('PaAggr', ARR(I), ''), ('PaSp', ARR(OBJ(SD)), ''),
                   ('PaActor', OBJ(unreal.SkeletalMeshActor), ''), ('PaLight75', OBJ(unreal.PointLight), ''), ('ViewTexG', TX, ''), ('ViewTexV', TX, ''), ('ViewTexDrop', TX, ''), ('ViewTexFog', TX, ''), ('ViewTexBlood', TX, ''), ('LoadTex', ARR(TX), ''), ('LoadIdx', I, '-1'), ('LoadTI', I, '-1'), ('LoadOpts', S, ''), ('LoadFrames', I, '0'), ('LoadT0', R, '-100'), ('MapOpt', ARR(S), ''), ('MapTitle', ARR(S), ''), ('EqPage', I, '0'), ('EqPages', ARR(I), '')]:   # fix36 mods + CAND75r8/r11 mask FX
    var(Hbp, n_, t_, d_)
for n_, t_, d_ in [('GameMode', I, '1'), ('EnhTool', I, '0'), ('EnhHover', I, '-1'), ('EnhLast', B, 'false'), ('EnhIcon', ARR(TX), ''), ('EnhName', ARR(S), ''), ('EnhDesc', ARR(S), ''),
                   ('EnhCellTex', TX, ''), ('EnhCellSel', TX, ''), ('EnhFrameTex', TX, ''), ('EnhCapTex', TX, ''), ('EnhBgTex', TX, ''), ('EnhBubTex', TX, '')]:   # ENH19 Enhanced game mode
    var(Hbp, n_, t_, d_)
vars_(Hbp, [('EnhCols', I, '3')])
vars_(Hbp, [('SharkRandom', I, '1'), ('SharkMin', I, '2'), ('SharkMax', I, '4'), ('SharkDeny', I, '0'), ('SharkQty31', ARR(I), ''), ('DiffSav31', I, '0'),
            ('ShkCfgOpen31', B, 'false'), ('ShkCfgRow31', I, '0'), ('ShkCfgFoot31', I, '1'), ('ShkCfgSum31', I, '0'),
            ('EqZone31', I, '1'), ('EqCell31', I, '0'), ('EqToolFoc31', I, '0'), ('EqBot31', I, '1'),
            ('R32PanelTex', TX, ''), ('R32BtnTex', TX, ''), ('R32BtnGoldTex', TX, ''), ('R32PillTex', TX, ''),
            ('R32PlateTex', TX, ''), ('R32TipTex', TX, ''), ('R32GlowTex', TX, ''),
            ('F12Prev33', B, 'false'), ('ShotToastPend33', B, 'false'), ('ShotToastUntil33', R, '-100')])   # SP30..R33 ocean-glass UI + F12 screenshot
vars_(Hbp, [('SimHover', B, 'false')])   # ENH19b QA hover hook
vars_(Hbp, [('EqNameW', ARR(S), ''), ('CarTitleW', ARR(S), '')])   # UILAYOUT: build-time wrapped equip names / mission titles ('|' = line break)
vars_(Hbp, [('G29Face', TX, ''), ('G29FaceMeg', TX, ''), ('G29Vig', TX, ''), ('G29Flash', TX, ''), ('G29Churn', TX, ''), ('G29Foam', TX, ''), ('G29Gulp', TX, '')])   # GRAB29 overlay art
vars_(Hbp, [('FovAsp60', R, '0')])   # UW60 aspect the Hor+ FOV was last applied for (0 = re-apply next frame)
vars_(Hbp, [('G35Face', TX, ''), ('G35FaceMeg', TX, ''), ('G35Vig', TX, '')])   # GWGRAB35 HQ jumpscare art (falls back to G29* when unset)
vars_(Hbp, [('BugMode', B, 'false'), ('BugFromDev', B, 'false'), ('BugNote', S, ''), ('BugSnapF', I, '0'),
            ('BugDrag', B, 'false'), ('BugDragX', R, '0'), ('BugDragY', R, '0'),
            ('BugCX', ARR(R), ''), ('BugCY', ARR(R), ''), ('BugCR', ARR(R), ''),
            ('DevDragI', I, '-1'), ('DevRNow', R, '0'), ('BugShCnt', I, '0'),
            ('GPMode27', B, 'false'), ('GPMX27', R, '512'), ('GPMY27', R, '384'), ('PrevMX27', R, '512'), ('PrevMY27', R, '384'),
            ('GPStartPrev27', B, 'false'), ('GPAPrev27', B, 'false'), ('GPBPrev27', B, 'false'), ('GPLBPrev27', B, 'false'), ('GPRBPrev27', B, 'false'),
            ('DPNext27', R, '0'), ('BestBtnD27', R, '999999'), ('BestBtnX27', R, '512'), ('BestBtnY27', R, '384'), ('BestBtnOk27', B, 'false'),
            ('LookSens28', R, '1.0'), ('InvertY28', I, '0'), ('LookSync28', B, 'false'), ('SetRow28', I, '0'), ('GPAdj28', I, '0'), ('GPAFire28', B, 'false'),
            ('GPXPrev28', B, 'false'), ('GPYPrev28', B, 'false'), ('GPAdjNext28', R, '0'),
            ('XboxGlyphTex', TX, ''), ('XboxDiagTex', TX, ''), ('GPPrevScr30', I, '-99'),
            ('LoadTips30', ARR(S), ''), ('LoadTipIdx30', I, '0'), ('LoadAnyPrev30', B, 'true'), ('DevMenu34', I, '0'),
            ('PauseRow34', I, '0'), ('PauseCol34', I, '1'), ('FovSync34', B, 'false')])   # CAND75r5 + R27..R34 native Xbox glyphs, diagram, loading tips, pause nav & dev-menu toggle
h_img = fn(Hbp, 'Img', [('Tx', TX), ('X1', R), ('Y1', R), ('X2', R), ('Y2', R), ('U', R), ('V', R), ('UW', R), ('VH', R), ('Cr', R), ('Cg', R), ('Cb', R), ('Ca', R)])
h_txt = fn(Hbp, 'Txt', [('Str', S), ('X', R), ('Y', R), ('W', R), ('Sc', R), ('F', I), ('Cr', R), ('Cg', R), ('Cb', R), ('Ca', R), ('Sp', R)])
h_btn = fn(Hbp, 'HandleBtn', [('Id', I)])
h_resume = fn(Hbp, 'Resume')
h_pause = fn(Hbp, 'PauseTo', [('Scr', I)])
h_game = fn(Hbp, 'DrawGame')
h_menu = fn(Hbp, 'DrawMenu')
h_mcam = fn(Hbp, 'MenuCam')
for n_, t_, d_ in [('Sav', OBJ(SVc), ''), ('SavLoaded', B, 'false'), ('SavFound', B, 'false'), ('LvlI', I, '-1')]: var(Hbp, n_, t_, d_)
h_veg = fn(Hbp, 'ApplyVeg'); h_assets = fn(Hbp, 'ApplyAssets'); h_fish = fn(Hbp, 'ApplyFish'); h_apply = fn(Hbp, 'ApplyGfx'); h_rtx = fn(Hbp, 'ApplyRTX'); h_load = fn(Hbp, 'LoadSave'); h_write = fn(Hbp, 'WriteSave'); h_rec = fn(Hbp, 'RecordHunt')
h_cload = fn(Hbp, 'LoadCareer'); h_cwrite = fn(Hbp, 'WriteCareer'); h_crec = fn(Hbp, 'CareerRecord'); h_eqfix = fn(Hbp, 'EqFix')   # C1 career
h_ctlload = fn(Hbp, 'LoadControls'); h_ctlwrite = fn(Hbp, 'WriteControls')   # S25 F
h_dev = fn(Hbp, 'DrawDev')   # CAND75r5: live in-game Dev Level Tuner overlay (F8/F9)
BEL.compile_blueprint(Hbp)
def im(g, tex, x1, y1, x2, y2, u=0.0, v=0.0, uw=1.0, vh=1.0, c=(1.0, 1.0, 1.0, 1.0)):
    return g.call(HCP + ':Img', Tx=tex, X1=x1, Y1=y1, X2=x2, Y2=y2, U=u, V=v, UW=uw, VH=vh, Cr=c[0], Cg=c[1], Cb=c[2], Ca=c[3])
def tx(g, s_, x, y, w, sc, f=0, c=(1.0, 1.0, 1.0, 1.0), sp=1.0):
    return g.call(HCP + ':Txt', Str=s_, X=x, Y=y, W=w, Sc=sc, F=f, Cr=c[0], Cg=c[1], Cb=c[2], Ca=c[3], Sp=sp)
def aget(g, arr, i): return g.pure(KA + ':Array_Get', TargetArray=g.get(arr), Index=i)
def T_(g, i): return aget(g, 'Tex', i)
def i2s(g, v): return g.pure(KStr + ':Conv_IntToString', InInt=v)
def f2s(g, v): return g.pure(KStr + ':Conv_DoubleToString', InDouble=v)
def ftr(g, v): return g.pure(KM + ':FTrunc', A=v)
ENH19_DESC_O = 'The original Shark! Hunting the Great White|experience, as released. Click to switch.'
ENH19_DESC_E = 'Extra dive gear the original never had: B uses|the tool you pick on the WEAPONS page - bait,|3 flares or an air bladder. Starts next dive.'   # ENH19b
ENH19_TOOLS = [('bait', 'BAIT', 'A bloody chunk of fish. Drop it, let the scent drift, and every shark in the area comes looking for dinner. The classic B key.'),   # ENH19b flavour copy (rules unchanged)
               ('flare', 'FLARE', 'Drops a flare to light up the area. It sinks slowly and burns red for up to 90 seconds - and a curious shark may swing by for a closer look. 3 per dive.'),
               ('air_bladder', 'AIR BLADDER', 'Quickly rise to the surface when things turn ugly - but careful of depth sickness: pull it deeper than 50 ft and the rush up costs you 20 health. One per dive.')]
def eqok(i_):   # C1 career: item selectable? Random mode (CarSel < 0): all items; career: profile career >= item career, or the item's secret found
    return g.expr('(CarSel < 0) || (l >= c) || (m != 0)', l=g.get('CarLvl'), c=aget(g, 'EqCar', i_), m=g.pure(KM + ':And_IntInt', A=g.get('CarBon'), B=aget(g, 'EqBonM', i_)))
try:
    # ---- Img
    g = h_img; E = g.entry
    col = g.pure(KM + ':MakeColor', R=E('Cr'), G=E('Cg'), B=E('Cb'), A=E('Ca'))
    g.call(HUDP + ':DrawTexture', Texture=E('Tx'), ScreenX=g.expr('OX + a*SX', a=E('X1')), ScreenY=g.expr('OY + a*SY', a=E('Y1')),
           ScreenW=g.expr('(b-a)*SX', a=E('X1'), b=E('X2')), ScreenH=g.expr('(b-a)*SY', a=E('Y1'), b=E('Y2')),
           TextureU=E('U'), TextureV=E('V'), TextureUWidth=E('UW'), TextureVHeight=E('VH'), TintColor=col, BlendMode='BLEND_Translucent', Scale=1.0)
    # ---- Txt: glyph-atlas text from the original .font bitmaps
    g = h_txt; E = g.entry
    g.set('TxChars', g.pure(KStr + ':GetCharacterArrayFromString', SourceString=E('Str')))
    g.set('TxW', 0.0)
    def gidx(el): return g.expr('f*256 + c', f=E('F'), c=g.pure(KStr + ':GetCharacterAsNumber', SourceString=el, Index=0))
    def wsum(el, i):
        gi = gidx(el)
        g.set('TxW', g.expr('TxW + w*k + p', w=aget(g, 'GlyphW', gi), k=E('Sc'), p=E('Sp')))
    g.FOREACH(g.get('TxChars'), wsum)
    # shrink to fit: when a box width is given and the string is wider, scale glyphs and spacing down uniformly
    g.set('TxK', g.pure(KM + ':SelectFloat', A=g.expr('w / max(1.0, TxW)', w=E('W')), B=1.0, bPickA=g.expr('(w > 0.0) && (TxW > w)', w=E('W'))))
    g.set('TxCX', g.pure(KM + ':SelectFloat', A=g.expr('x + (w - TxW*TxK)/2.0', x=E('X'), w=E('W')), B=E('X'), bPickA=g.expr('w > 0.0', w=E('W'))))
    col = g.pure(KM + ':MakeColor', R=E('Cr'), G=E('Cg'), B=E('Cb'), A=E('Ca'))
    def drawc(el, i):
        gi = gidx(el)
        gw = aget(g, 'GlyphW', gi); gh = aget(g, 'GlyphH', gi)
        g.call(HUDP + ':DrawTexture', Texture=aget(g, 'FontTex', E('F')), ScreenX=g.expr('OX + TxCX*SX'), ScreenY=g.expr('OY + (y + h*k*(1.0 - TxK)*0.5)*SY', y=E('Y'), h=gh, k=E('Sc')),
               ScreenW=g.expr('w*k*TxK*SX', w=gw, k=E('Sc')), ScreenH=g.expr('h*k*TxK*SY', h=gh, k=E('Sc')),
               TextureU=g.expr('u/256.0', u=aget(g, 'GlyphU', gi)), TextureV=g.expr('v/th', v=aget(g, 'GlyphV', gi), th=aget(g, 'FontH', E('F'))),   # UIFONT: V over FontH (bold ext atlas is 256x512)
               TextureUWidth=g.expr('w/256.0', w=gw), TextureVHeight=g.expr('h/th', h=gh, th=aget(g, 'FontH', E('F'))), TintColor=col, BlendMode='BLEND_Translucent', Scale=1.0)
        g.set('TxCX', g.expr('TxCX + (w*k + p)*TxK', w=gw, k=E('Sc'), p=E('Sp')))
    g.FOREACH(g.get('TxChars'), drawc)
    # ---- Resume / PauseTo
    g = h_resume
    g.IF(g.pure(KS + ':IsValid', Object=g.get('DiverRef')), lambda: g.oset(g.get('DiverRef'), 'LMBPrev', True, DCP))   # UIC31: menu click consumed (no spear on resume)
    g.set('Screen', -1); g.call(GS + ':SetGamePaused', bPaused=False)
    g.set('bShowMouseCursor', False, '/Script/Engine.PlayerController', target=g.pure(GS + ':GetPlayerController', PlayerIndex=0))
    g.call('/Script/UMG.WidgetBlueprintLibrary:SetInputMode_GameOnly', PlayerController=g.pure(GS + ':GetPlayerController', PlayerIndex=0))
    g = h_pause
    g.set('Screen', g.entry('Scr')); g.set('PauseRow34', 0); g.set('PauseCol34', 1); g.call(GS + ':SetGamePaused', bPaused=True)
    g.set('bShowMouseCursor', True, '/Script/Engine.PlayerController', target=g.pure(GS + ':GetPlayerController', PlayerIndex=0))
    g.call('/Script/UMG.WidgetBlueprintLibrary:SetInputMode_GameAndUIEx', PlayerController=g.pure(GS + ':GetPlayerController', PlayerIndex=0), InMouseLockMode='DoNotLock', bHideCursorDuringCapture=False)   # menus: release the hunt's GameOnly mouse capture (it persists across OpenLevel)
    # ---- HandleBtn (original button ids from the ui/*.scr files)
    g = h_btn
    g.play(SND('int_click'))
    g.IF(g.pure(KS + ':IsValid', Object=g.get('DiverRef')), lambda: g.oset(g.get('DiverRef'), 'LMBPrev', True, DCP))   # UIC31: menu click consumed (no spear on resume)
    def on(scr, ids, fn_):
        cond = '(BtnScr == %d) && (%s)' % (scr, ' || '.join('(Id == %d)' % i for i in ids))
        g.IF(g.expr(cond, Id=g.entry('Id')), fn_)
    def go(n): return lambda: g.set('Screen', n)
    def msg(t): return lambda: (g.set('MenuMsg', t), g.set('MenuMsgUntil', g.expr('Now + 3.0')))
    g.set('BtnScr', g.get('Screen'))  # dispatch on the screen the click happened on (no chained handlers)
    on(0, [2], go(2)); on(0, [1], lambda: (g.set('ShkCfgOpen31', False), g.set('Screen', 1))); on(0, [3], go(7)); on(0, [4], go(5)); on(0, [5], go(4)); on(0, [6], go(6))
    on(0, [6], lambda: g.set('CredT0', g.get('Now')))
    on(0, [7], lambda: g.call(KS + ':QuitGame', SpecificPlayer=g.pure(GS + ':GetPlayerController', PlayerIndex=0), QuitPreference='Quit', bIgnorePlatformRestrictions=False))
    for k_ in range(3):
        on(1, [5 + k_], lambda k_=k_: (g.oset(g.get('GM'), 'Difficulty', float(k_), GCP), g.set('DiffSav31', k_ + 1), g.call(HCP + ':WriteSave')))
    on(1, [3], go(0))
    on(1, [1], lambda: g.set('MapIdx', g.pure(KM + ':Percent_IntInt', A=g.expr('MapIdx + n - 1', n=g.pure(KA + ':Array_Length', TargetArray=g.get('MapLevels'))), B=g.pure(KA + ':Array_Length', TargetArray=g.get('MapLevels')))))   # fix36 mods: any list length
    on(1, [2], lambda: g.set('MapIdx', g.pure(KM + ':Percent_IntInt', A=g.expr('MapIdx + 1'), B=g.pure(KA + ':Array_Length', TargetArray=g.get('MapLevels')))))
    def huntopt(): return g.pure(KStr + ':Concat_StrStr', A='hunt?diff=', B=g.pure(KStr + ':Conv_IntToString', InInt=g.pure(KM + ':Round', A=g.oget(g.get('GM'), 'Difficulty', GCP))))
    def esel(c): return aget(g, 'EqSel', c)
    def start():
        g.call(HCP + ':EqFix')   # C1 career + R25: never dive with locked or removed mod gear
        g.set('MapIdx', g.pure(KM + ':Clamp', Value=g.get('MapIdx'), Min=0, Max=g.pure(KM + ':Max', A=0, B=g.expr('n - 1', n=g.pure(KA + ':Array_Length', TargetArray=g.get('MapLevels'))))))
        o2 = g.expr('a + b + c + d', a=aget(g, 'EqO2', esel(0)), b=aget(g, 'EqO2', esel(1)), c=aget(g, 'EqO2', esel(2)), d=aget(g, 'EqO2', esel(3)))
        spd = g.expr('a + b + c + d', a=aget(g, 'EqSpd', esel(0)), b=aget(g, 'EqSpd', esel(1)), c=aget(g, 'EqSpd', esel(2)), d=aget(g, 'EqSpd', esel(3)))
        def sq_at31(qi):
            return g.pure(KM + ':SelectInt', A=aget(g, 'SharkQty31', qi), B=0, bPickA=g.expr('q_l > %d' % qi, q_l=g.pure(KA + ':Array_Length', TargetArray=g.get('SharkQty31'))))
        sqv31_ = [sq_at31(qi) for qi in range(9)]
        sq_s1_ = g.expr('a + b + c', a=sqv31_[0], b=sqv31_[1], c=sqv31_[2])
        sq_s2_ = g.expr('a + b + c', a=sqv31_[3], b=sqv31_[4], c=sqv31_[5])
        sq_s3_ = g.expr('a + b + c', a=sqv31_[6], b=sqv31_[7], c=sqv31_[8])
        sq_tot31_ = g.expr('a + b + c', a=sq_s1_, b=sq_s2_, c=sq_s3_)
        sq_str31_ = cat(g, i2s(g, sqv31_[0]), '+', i2s(g, sqv31_[1]), '+', i2s(g, sqv31_[2]), '+', i2s(g, sqv31_[3]), '+', i2s(g, sqv31_[4]), '+', i2s(g, sqv31_[5]), '+', i2s(g, sqv31_[6]), '+', i2s(g, sqv31_[7]), '+', i2s(g, sqv31_[8]))
        srnd_on31_ = g.expr('CarSel < 0')
        opts = cat(g, huntopt(), '?w=', i2s(g, aget(g, 'EqVal', esel(0))), '?tank=', i2s(g, aget(g, 'EqVal', esel(1))), '?o2=', f2s(g, o2), '?spd=', f2s(g, spd), aget(g, 'MapOpt', g.get('MapIdx')), g.pure(KM + ':SelectString', A=cat(g, '?career=', i2s(g, g.get('CarSel'))), B='', bPickA=g.expr('CarSel >= 0')),
                   g.pure(KM + ':SelectString', A=cat(g, '?gm=1?tool=', i2s(g, g.pure(KM + ':Clamp', Value=g.get('EnhTool'), Min=0, Max=2))), B='?gm=0', bPickA=g.expr('GameMode == 1')),   # C1 career + ENH19 game mode
                   g.pure(KM + ':SelectString', A=cat(g, '?srnd=1?smin=', i2s(g, g.get('SharkMin')), '?smax=', i2s(g, g.get('SharkMax')), '?sden=', i2s(g, g.get('SharkDeny')), '?sqty=', sq_str31_), B='', bPickA=srnd_on31_))   # R31: honor random mission defaults (Min=2, Max=4, all species) & custom overrides!
        g.set('LoadOpts', opts); g.set('LoadIdx', g.get('MapIdx')); g.set('LoadTI', g.pure(KA + ':Array_Find', TargetArray=g.get('MapLevels'), ItemToFind=aget(g, 'MapLevels', g.get('MapIdx')))); g.set('LoadFrames', 0); g.set('LoadAnyPrev30', True)
        g.set('LoadTipIdx30', g.pure(KM + ':RandomIntegerInRange', Min=0, Max=g.pure(KM + ':Max', A=0, B=g.expr('n - 1', n=g.pure(KA + ':Array_Length', TargetArray=g.get('LoadTips30'))))))
        g.set('Screen', 14)   # fix38 + R30: loading screen with diver tips -> press any button to launch
    # random mission -> EQUIP -> original loadout screen (ui/mequip.scr) -> DIVE !
    on(1, [4], lambda: (g.set('CarSel', -1), g.set('ShkCfgOpen31', False), g.set('Screen', 8), g.set('EqTab', 0), g.set('EqPage', 0), g.set('EqZone31', 1), g.set('EqCell31', 0), g.set('EqToolFoc31', 0), g.set('EqBot31', 1), g.call(HCP + ':EqFix')))   # C1+R25+R31
    on(8, [1], lambda: g.IF(g.expr('CarSel >= 0'), go(3), go(1))); on(8, [2], start)   # C1 career: BACK -> mission screen
    def _eqtab0(k_):   # fix36 mods: active tab clicked again -> next page
        g.IF(g.expr('EqTab == %d' % k_), lambda: g.set('EqPage', g.pure(KM + ':Percent_IntInt', A=g.expr('EqPage + 1'), B=g.pure(KM + ':Max', A=1, B=aget(g, 'EqPages', k_)))),
             lambda: (g.set('EqTab', k_), g.set('EqPage', 0)))
    def _eqtab(k_):   # ENH19b: Enhanced = category pages (tab / top box opens the category, never pages); Original = fix36 behaviour
        g.IF(g.expr('GameMode == 1'), lambda: (g.set('EqTab', k_), g.set('EqPage', 0)), lambda: _eqtab0(k_))
    for k_ in range(4):
        on(8, [12 + k_], lambda k_=k_: _eqtab(k_))
    on(2, [1], go(0))
    # C1 career (ui/mcareer.scr + ui/mcarmission.scr): MISSION -> mission screen (missions in order; the next unplayed one preselected), CLEAR (click twice), profile slots (single Windows-account profile),
    # mission screen: SELECT MISSION prev/next among the unlocked missions, BACK -> career, EQUIP -> loadout with the career gear rules
    on(2, [2, 3], lambda: (g.set('CarPick', g.pure(KM + ':Min', A=g.get('CarLvl'), B=7)), g.set('Screen', 3)))
    def clr_():
        def do_():
            g.set('CarLvl', 0); g.set('CarBon', 0); g.set('CarPick', 0); g.set('CarClr', -100.0); g.call(HCP + ':WriteCareer'); msg('CAREER CLEARED')()
        g.IF(g.expr('Now - CarClr < 4.0'), do_, lambda: (g.set('CarClr', g.get('Now')), msg('CLICK CLEAR AGAIN TO RESET THE CAREER')()))
    on(2, [5], clr_)
    on(2, [7, 8, 9, 10, 11], msg('PROFILE: WINDOWS ACCOUNT'))
    on(3, [1], go(2)); on(4, [2], go(0))  # mission screen BACK -> career; settings cancel
    on(3, [3], lambda: g.set('CarPick', g.pure(KM + ':Max', A=g.expr('CarPick - 1'), B=0)))
    on(3, [4], lambda: g.set('CarPick', g.pure(KM + ':Min', A=g.expr('CarPick + 1'), B=g.pure(KM + ':Min', A=g.get('CarLvl'), B=7))))
    on(3, [2], lambda: (g.set('CarSel', g.get('CarPick')), g.set('MapIdx', aget(g, 'CarMap', g.get('CarPick'))), g.set('Screen', 8), g.set('EqTab', 0), g.set('EqPage', 0), g.set('EqZone31', 1), g.set('EqCell31', 0), g.set('EqToolFoc31', 0), g.set('EqBot31', 1), g.call(HCP + ':EqFix')))
    # settings tabs: 10 graphics, 11 sound, 12 controls, 13 performance
    for k_ in range(4):
        on(4, [10 + k_], lambda k_=k_: g.set('SetTab', k_))
    def apply_bri_live(g_):
        pc_b = g_.pure(GS + ':GetPlayerController', PlayerIndex=0)
        g_.IF(g_.pure(KS + ':IsValid', Object=g_.get('GM')),
              lambda: g_.call(GCP + ':ApplyUserBri', self=g_.get('GM'), Bri=g_.get('GfxBright'), WBri=g_.get('GfxWaterBri')),
              lambda: g_.call(KS + ':ExecuteConsoleCommand', Command=cat(g_, 'gamma ', f2s(g_, g_.expr('GfxBright * 2.2'))), SpecificPlayer=pc_b))
    on(4, [3], lambda: (g.set('GameMode', 1), g.set('GfxRes', 2), g.set('GfxWin', 0), g.set('GfxQual', 3), g.set('GfxVSync', 1), g.set('GfxBright', 1.0), g.set('GfxWaterBri', 1.0), g.set('GfxFOV', 80.0), g.set('GfxView', 1), g.set('GfxRTX', 0), g.set('GfxDLSS', 0), g.set('GfxFG', 0), g.set('GfxNR', 0), g.set('GfxVeg', 2), g.set('GfxAsset', 0), g.set('GfxFish', 1), g.set('SharkMin', 2), g.set('SharkMax', 4), g.set('SharkDeny', 0), g.call(KA + ':Array_Clear', TargetArray=g.get('SharkQty31')), g.call(KA + ':Array_Resize', TargetArray=g.get('SharkQty31'), Size=9), g.set('ShkCfgSum31', 0), g.set('LookSens28', 1.0), g.set('InvertY28', 0), g.set('LookSync28', False), g.set('DevMenu34', 0), g.call(HCP + ':ApplyGfx'), g.call(HCP + ':ApplyVeg'), g.call(HCP + ':ApplyAssets'), g.call(HCP + ':ApplyFish'), g.call(HCP + ':WriteSave'), msg('DEFAULTS RESTORED')()))
    on(4, [4], msg('PROFILE SYSTEM: USE WINDOWS ACCOUNT SAVE'))
    def apply_gfx():
        # real apply: GameUserSettings + r.SetRes / scalability / gamma / fov (verified to stick)
        pc = g.pure(GS + ':GetPlayerController', PlayerIndex=0)
        def cmd(c): g.call(KS + ':ExecuteConsoleCommand', Command=c, SpecificPlayer=pc)
        # resolution string by GfxRes 0..4
        r3 = res60(g)   # UW60: 0..4 = 16:9 as before, 5..8 = ultrawide
        # window suffix: 0 fullscreen f, 1 windowed w, 2 borderless wf
        s0 = g.pure(KM + ':SelectString', A='f', B='w', bPickA=g.expr('GfxWin == 0'))
        sfx = g.pure(KM + ':SelectString', A=s0, B='wf', bPickA=g.expr('GfxWin <= 1'))
        cmd(cat(g, 'r.SetRes ', r3, sfx))
        g.call(KS + ':PrintString', InString=cat(g, '[gfx61] res=', r3, sfx, ' idx=', i2s(g, g.get('GfxRes'))), bPrintToScreen=False, bPrintToLog=True)   # NATIVE61
        cmd(cat(g, 'r.VSync ', i2s(g, g.get('GfxVSync'))))
        # quality 0..3 -> ResolutionQuality 25/50/75/100 + matching sg.*
        cmd(cat(g, 'sg.ResolutionQuality ', i2s(g, g.expr('25 + GfxQual * 25'))))
        cmd(cat(g, 'sg.ViewDistanceQuality ', i2s(g, g.get('GfxQual'))))
        cmd(cat(g, 'sg.AntiAliasingQuality ', i2s(g, g.get('GfxQual'))))
        cmd(cat(g, 'sg.ShadowQuality ', i2s(g, g.get('GfxQual'))))
        cmd(cat(g, 'sg.PostProcessQuality ', i2s(g, g.get('GfxQual'))))
        cmd(cat(g, 'sg.TextureQuality ', i2s(g, g.get('GfxQual'))))
        cmd(cat(g, 'sg.EffectsQuality ', i2s(g, g.get('GfxQual'))))
        cmd(cat(g, 'sg.FoliageQuality ', i2s(g, g.get('GfxQual'))))
        cmd(cat(g, 'sg.ShadingQuality ', i2s(g, g.get('GfxQual'))))
        # R32 Zero-Flicker CVar lock (exact sync with @gfx-water #397 — keeps r.EyeAdaptationQuality intact for 16/16 calibrated exposures!)
        for _zf_c in ('r.ContactShadows 0', 'r.DistanceFieldShadowing 0', 'r.Shadow.PerObject 0', 'r.Shadow.CSM.TransitionScale 1.0', 'r.CapsuleShadows 0', 'r.MotionBlurQuality 0'):
            cmd(_zf_c)
        # R22+R32: brightness (UE DisplayGamma = GfxBright * 2.2) + Underwater Brightness/Visibility via GM:ApplyUserBri!
        # Preserve any custom DevTuneV6_ preset OR baked R31 author preset on boot when user brightness is still at default 1.0 / 1.0.
        def app_bri_gfx():
            has_dsav = g.pure(KS + ':IsValid', Object=g.oget(g.get('GM'), 'DevSav', GCP))
            has_bk32 = g.oget(g.get('GM'), 'DevBaked31', GCP)
            is_def_b = g.expr('(abs(GfxBright - 1.0) < 0.005) && (abs(GfxWaterBri - 1.0) < 0.005)')
            g.IF(g.expr('q_d && (q_s || q_b)', q_d=is_def_b, q_s=has_dsav, q_b=has_bk32),
                 lambda: g.call(KS + ':PrintString', InString='[gfx34] preserved baked/custom map preset gamma', bPrintToScreen=False, bPrintToLog=True),
                 lambda: g.call(GCP + ':ApplyUserBri', self=g.get('GM'), Bri=g.get('GfxBright'), WBri=g.get('GfxWaterBri')))
        g.IF(g.pure(KS + ':IsValid', Object=g.get('GM')), app_bri_gfx,
             lambda: cmd(cat(g, 'gamma ', f2s(g, g.expr('GfxBright * 2.2')))))
        g.set('FovAsp60', 0.0); g.set('FovSync34', False)   # UW60+R34: re-apply Hor+ FOV cleanly on next frame without locking Cam FOV during aim zoom
        # fix35: NVIDIA DLSS 4.5 plugin (project Plugins/NVIDIA_DLSS45). After sg.ResolutionQuality so r.ScreenPercentage wins.
        # GfxDLSS 0 off / 1 DLAA (100%) / 2 Quality 66.7 / 3 Balanced 58 / 4 Performance 50. Missing cvars (no RTX/plugin) are harmless no-ops.
        cmd(g.pure(KM + ':SelectString', A='r.NGX.DLSS.Enable 0', B='r.NGX.DLSS.Enable 1', bPickA=g.expr('GfxDLSS == 0')))
        spd = g.pure(KM + ':SelectString', A='100', B=g.pure(KM + ':SelectString', A='66.7', B=g.pure(KM + ':SelectString', A='58', B='50', bPickA=g.expr('GfxDLSS == 3')), bPickA=g.expr('GfxDLSS == 2')), bPickA=g.expr('GfxDLSS <= 1'))
        g.IF(g.expr('GfxDLSS > 0'), lambda: cmd(cat(g, 'r.ScreenPercentage ', spd)))
        # Frame Gen: GfxFG 0 off / 1 2x / 2 3x / 3 4x -> r.Streamline.DLSSG.FramesToGenerate 1..3 (Reflex auto-enabled by DLSS-G)
        cmd(g.pure(KM + ':SelectString', A='r.Streamline.DLSSG.Enable 0', B='r.Streamline.DLSSG.Enable 1', bPickA=g.expr('GfxFG == 0')))
        cmd(cat(g, 'r.Streamline.DLSSG.FramesToGenerate ', i2s(g, g.pure(KM + ':SelectInt', A=1, B=g.get('GfxFG'), bPickA=g.expr('GfxFG == 0')))))
        g.call(KS + ':PrintString', InString=cat(g, '[dlss] mode=', i2s(g, g.get('GfxDLSS')), ' fg=', i2s(g, g.get('GfxFG'))), bPrintToScreen=False, bPrintToLog=True)
        g.call(KS + ':PrintString', InString=cat(g, '[gfx] applied res=', r3, sfx, ' vsync=', i2s(g, g.get('GfxVSync')), ' q=', i2s(g, g.get('GfxQual')), ' gamma=', f2s(g, g.get('GfxBright')), ' wb=', f2s(g, g.get('GfxWaterBri')), ' fov=', f2s(g, g.get('GfxFOV')), ' view=', i2s(g, g.get('GfxView'))), bPrintToScreen=False, bPrintToLog=True)
        # CAND75r9: Hide EnhProp9 atmospheric props whenever Quality==LOW (0) OR GameMode==ORIGINAL (0)!
        g.call(GS + ':GetAllActorsWithTag', Tag='EnhProp9'); ep9h_ = N(g, g.cur.get_owning_node())
        g.FOREACH(ep9h_['OutActors'], lambda el, i: g.call('/Script/Engine.Actor:SetActorHiddenInGame', self=el, bNewHidden=g.expr('(GfxQual == 0) || (GameMode == 0)')))
        msg('GRAPHICS APPLIED')()
    # ---- persistence (SaveGame slot 'SharkSave'): settings + hunt records
    _gb = g
    g = h_apply; apply_gfx(); g.call(HCP + ':ApplyRTX')
    g = h_rtx
    def rtx_(on):
        pc = g.pure(GS + ':GetPlayerController', PlayerIndex=0)
        cl = (['r.RayTracing.Enable 1', 'r.Lumen.HardwareRayTracing 1', 'r.Lumen.HardwareRayTracing.LightingMode 2', 'r.RayTracing.Shadows 1', 'r.Lumen.Reflections.HardwareRayTracing 1'] if on else
              ['r.RayTracing.Shadows 0', 'r.Lumen.HardwareRayTracing.LightingMode 0', 'r.Lumen.HardwareRayTracing 0', 'r.RayTracing.Enable 0'])
        for c_ in cl: g.call(KS + ':ExecuteConsoleCommand', Command=c_, SpecificPlayer=pc)
        g.call(KS + ':PrintString', InString='[rtx] ' + ('on' if on else 'off'), bPrintToScreen=False, bPrintToLog=True)
    g.IF(g.expr('GfxRTX == 1'), lambda: rtx_(True), lambda: rtx_(False))
    GFXV = ('GfxRes', 'GfxWin', 'GfxQual', 'GfxVSync', 'GfxBright', 'GfxWaterBri', 'GfxFOV', 'GfxView', 'GfxDLSS', 'GfxFG', 'GfxNR', 'GfxRTX', 'GfxVeg', 'GfxAsset', 'GfxFish', 'LookSens28', 'InvertY28')   # fix37..R30
    ENH19V = ('GameMode', 'EnhTool', 'SharkRandom', 'SharkMin', 'SharkMax', 'SharkDeny', 'SharkQty31', 'DiffSav31', 'DevMenu34')   # ENH19 + SP30 + R31/R34 shark customizer, difficulty & F8 developer settings toggle
    g = h_veg   # fix37 veg: show the scatter tiers of this level (actors tagged Veg1 / Veg2 by levels/veg_build.py)
    for tag_, lv_ in (('Veg1', 1), ('Veg2', 2)):
        g.call(GS + ':GetAllActorsWithTag', Tag=tag_); vn_ = N(g, g.cur.get_owning_node())
        g.FOREACH(vn_['OutActors'], lambda el, i, lv_=lv_: g.call('/Script/Engine.Actor:SetActorHiddenInGame', self=el, bNewHidden=g.expr('GfxVeg < %d' % lv_)))
    g.call(KS + ':PrintString', InString=cat(g, '[veg] level ', i2s(g, g.get('GfxVeg'))), bPrintToScreen=False, bPrintToLog=True)
    g = h_assets   # fix40 assets scaffold: Original = stock; Enhanced tags reserved for future mesh/texture packs
    g.call(GS + ':GetAllActorsWithTag', Tag='AssetEnhAll'); aa_ = N(g, g.cur.get_owning_node())
    g.FOREACH(aa_['OutActors'], lambda el, i: g.call('/Script/Engine.Actor:SetActorHiddenInGame', self=el, bNewHidden=g.expr('GfxAsset != 1')))
    g.call(GS + ':GetAllActorsWithTag', Tag='AssetEnhVeg'); av_ = N(g, g.cur.get_owning_node())
    g.FOREACH(av_['OutActors'], lambda el, i: g.call('/Script/Engine.Actor:SetActorHiddenInGame', self=el, bNewHidden=g.expr('(GfxAsset != 1) && (GfxAsset != 2)')))
    g.call(KS + ':PrintString', InString=cat(g, '[assets] mode ', i2s(g, g.get('GfxAsset'))), bPrintToScreen=False, bPrintToLog=True)
    g = h_fish   # fix45 fish density: schools with Tier <= GfxFish spawned, the rest despawned (Original = stock herds only)
    g.call(GS + ':GetAllActorsOfClass', ActorClass=FSc.get_path_name()); fs45 = N(g, g.cur.get_owning_node())
    def fse45(el, i):
        c_ = g.cast(el, FSc, 'Actor', unreal.Actor)
        g.IF(g.expr('t <= GfxFish', t=g.oget(g.castout(c_), 'Tier', CP('BP_FishSchool'))), lambda: g.call(CP('BP_FishSchool') + ':SpawnSchool', self=g.castout(c_)), lambda: g.call(CP('BP_FishSchool') + ':DespawnSchool', self=g.castout(c_)))
    g.FOREACH(fs45['OutActors'], fse45)
    g.call(KS + ':PrintString', InString=cat(g, '[fish] density ', i2s(g, g.get('GfxFish'))), bPrintToScreen=False, bPrintToLog=True)
    g = h_load
    def ld_():
        c = g.cast(g.call(GS + ':LoadGameFromSlot', SlotName='SharkSave', UserIndex=0)['ReturnValue'], SVc, 'SaveGame', unreal.SaveGame)
        g.set('Sav', g.castout(c))
        for v_ in GFXV: g.set(v_, g.oget(g.get('Sav'), v_, SVP))
        # R22/R28 backward-compat guard: legacy SharkSave.sav lacked GfxWaterBri / LookSens28 (deserializes as 0.0 -> default to 1.0!)
        g.IF(g.expr('GfxBright < 0.25'), lambda: g.set('GfxBright', 1.0))
        g.IF(g.expr('GfxWaterBri < 0.25'), lambda: g.set('GfxWaterBri', 1.0))
        g.IF(g.expr('LookSens28 < 0.20'), lambda: g.set('LookSens28', 1.0))
        g.set('GfxBright', g.pure(KM + ':FClamp', Value=g.get('GfxBright'), Min=0.50, Max=2.00))
        g.set('GfxWaterBri', g.pure(KM + ':FClamp', Value=g.get('GfxWaterBri'), Min=0.50, Max=2.00))
        g.set('LookSens28', g.pure(KM + ':FClamp', Value=g.get('LookSens28'), Min=0.30, Max=2.50))
        g.set('GfxQual', g.pure(KM + ':Clamp', Value=g.get('GfxQual'), Min=0, Max=3))
        g.set('GfxView', g.pure(KM + ':Clamp', Value=g.get('GfxView'), Min=0, Max=2))
        g.set('GfxVeg', g.pure(KM + ':Clamp', Value=g.get('GfxVeg'), Min=0, Max=2))
        g.set('GfxFish', g.pure(KM + ':Clamp', Value=g.get('GfxFish'), Min=0, Max=2))
        g.set('InvertY28', g.pure(KM + ':Clamp', Value=g.get('InvertY28'), Min=0, Max=1))
        g.set('LookSync28', False)
        g.set('GfxNR', 0)
        for v_ in ENH19V: g.set(v_, g.oget(g.get('Sav'), v_, SVP))
        g.set('GameMode', g.pure(KM + ':Clamp', Value=g.get('GameMode'), Min=0, Max=1)); g.set('EnhTool', g.pure(KM + ':Clamp', Value=g.get('EnhTool'), Min=0, Max=2))
        g.IF(g.expr('SharkMin < 1'), lambda: g.set('SharkMin', 2))
        g.IF(g.expr('SharkMax < 1'), lambda: g.set('SharkMax', 4))
        g.set('SharkRandom', 1); g.set('SharkMin', g.pure(KM + ':Clamp', Value=g.get('SharkMin'), Min=1, Max=8)); g.set('SharkMax', g.pure(KM + ':Clamp', Value=g.pure(KM + ':Max', A=g.get('SharkMax'), B=g.get('SharkMin')), Min=1, Max=8))   # SP30
        g.set('DiffSav31', g.pure(KM + ':Clamp', Value=g.get('DiffSav31'), Min=0, Max=3))
        g.set('DevMenu34', g.pure(KM + ':Clamp', Value=g.get('DevMenu34'), Min=0, Max=1))
        def restore_diff34():
            has_do34 = g.pure(GS + ':HasOption', Options=g.oget(g.get('GM'), 'OptionsString', '/Script/Engine.GameModeBase'), InKey='diff')
            g.IF(g.expr('!h', h=has_do34), lambda: g.oset(g.get('GM'), 'Difficulty', g.expr('DiffSav31 - 1.0'), GCP))
        g.IF(g.expr('(DiffSav31 >= 1) && v', v=g.pure(KS + ':IsValid', Object=g.get('GM'))), restore_diff34)
        g.set('SavFound', True)
    def mk_():
        c = g.cast(g.call(GS + ':CreateSaveGameObject', SaveGameClass=SVP)['ReturnValue'], SVc, 'SaveGame', unreal.SaveGame)
        g.set('Sav', g.castout(c))
        g.set('GfxNR', 0)
    ex_ = g.call(GS + ':DoesSaveGameExist', SlotName='SharkSave', UserIndex=0)['ReturnValue']
    g.IF(ex_, ld_, mk_)
    g.call(KA + ':Array_Resize', TargetArray=g.get('SharkQty31'), Size=9)
    g.set('ShkCfgSum31', 0)
    g.FOR(0, 8, lambda qi: g.set('ShkCfgSum31', g.expr('ShkCfgSum31 + q', q=aget(g, 'SharkQty31', qi))))
    def rs_():
        g.call(KA + ':Array_Resize', TargetArray=g.oget(g.get('Sav'), 'LevelBest', SVP), Size=17)
        g.call(KA + ':Array_Resize', TargetArray=g.oget(g.get('Sav'), 'LevelKills', SVP), Size=17)
        g.call(KA + ':Array_Resize', TargetArray=g.oget(g.get('Sav'), 'SharkQty31', SVP), Size=9)
        g.call(KS + ':PrintString', InString=cat(g, '[save] loaded found=', g.pure(KStr + ':Conv_BoolToString', InBool=g.get('SavFound')), ' hunts=', i2s(g, g.oget(g.get('Sav'), 'Hunts', SVP)), ' res=', i2s(g, g.get('GfxRes')), ' q=', i2s(g, g.get('GfxQual')), ' gm=', i2s(g, g.get('GameMode')), ' smin=', i2s(g, g.get('SharkMin')), ' smax=', i2s(g, g.get('SharkMax')), ' sden=', i2s(g, g.get('SharkDeny'))), bPrintToScreen=False, bPrintToLog=True)
    g.IF(g.pure(KS + ':IsValid', Object=g.get('Sav')), rs_)
    g.set('MapIdx', g.pure(KM + ':Clamp', Value=g.get('MapIdx'), Min=0, Max=g.pure(KM + ':Max', A=0, B=g.expr('n - 1', n=g.pure(KA + ':Array_Length', TargetArray=g.get('MapLevels'))))))
    g.call(HCP + ':EqFix')
    g = h_write
    def wr_():
        for v_ in GFXV: g.oset(g.get('Sav'), v_, g.get(v_), SVP)
        for v_ in ENH19V: g.oset(g.get('Sav'), v_, g.get(v_), SVP)
        g.call(GS + ':SaveGameToSlot', SaveGameObject=g.get('Sav'), SlotName='SharkSave', UserIndex=0)
        g.call(KS + ':PrintString', InString=cat(g, '[save] written hunts=', i2s(g, g.oget(g.get('Sav'), 'Hunts', SVP)), ' res=', i2s(g, g.get('GfxRes')), ' q=', i2s(g, g.get('GfxQual')), ' gm=', i2s(g, g.get('GameMode')), ' smin=', i2s(g, g.get('SharkMin')), ' smax=', i2s(g, g.get('SharkMax')), ' sden=', i2s(g, g.get('SharkDeny'))), bPrintToScreen=False, bPrintToLog=True)
    g.IF(g.pure(KS + ':IsValid', Object=g.get('Sav')), wr_)
    g = h_rec
    def rec_():
        sv = lambda: g.get('Sav')
        gmv = lambda: g.get('GM')
        g.oset(sv(), 'Hunts', g.expr('a + 1', a=g.oget(sv(), 'Hunts', SVP)), SVP)
        g.oset(sv(), 'Wins', g.expr('a + b', a=g.oget(sv(), 'Wins', SVP), b=g.pure(KM + ':SelectInt', A=1, B=0, bPickA=g.oget(gmv(), 'Success', GCP))), SVP)
        g.oset(sv(), 'TotalKills', g.expr('a + b', a=g.oget(sv(), 'TotalKills', SVP), b=g.oget(gmv(), 'Kills', GCP)), SVP)
        cln_ = g.call(GS + ':GetCurrentLevelName', bRemovePrefixString=True)['ReturnValue']
        lv = g.pure(KStr + ':Concat_StrStr', A='/Game/Shark/Maps/', B=cln_)
        g.set('LvlI', g.pure(KA + ':Array_Find', TargetArray=g.get('MapLevels'), ItemToFind=lv))
        def upd_():
            cb_ = g.pure(KA + ':Array_Get', TargetArray=g.oget(sv(), 'LevelBest', SVP), Index=g.get('LvlI'))['Item']
            g.call(KA + ':Array_Set', TargetArray=g.oget(sv(), 'LevelBest', SVP), Index=g.get('LvlI'), Item=g.expr('max(a, b)', a=cb_, b=g.oget(gmv(), 'ScoreTotal', GCP)), bSizeToFit=True)
            ck_ = g.pure(KA + ':Array_Get', TargetArray=g.oget(sv(), 'LevelKills', SVP), Index=g.get('LvlI'))['Item']
            g.call(KA + ':Array_Set', TargetArray=g.oget(sv(), 'LevelKills', SVP), Index=g.get('LvlI'), Item=g.expr('a + b', a=ck_, b=g.oget(gmv(), 'Kills', GCP)), bSizeToFit=True)
        g.IF(g.expr('LvlI >= 0'), upd_)
        g.call(KS + ':PrintString', InString=cat(g, '[save] hunt recorded level ', i2s(g, g.get('LvlI')), ' kills ', i2s(g, g.oget(gmv(), 'Kills', GCP))), bPrintToScreen=False, bPrintToLog=True)
        g.call(HCP + ':WriteSave')
    g.IF(g.pure(KS + ':IsValid', Object=g.get('Sav')), rec_)
    # C1 career persistence: BP_CareerSave in slot CarSlot ('SharkCareer'; QA launches: -SharkCareerSlot=<name>) - never the SharkSave slot
    g = h_cload
    def cld_():
        c = g.cast(g.call(GS + ':LoadGameFromSlot', SlotName=g.get('CarSlot'), UserIndex=0)['ReturnValue'], CSVc, 'SaveGame', unreal.SaveGame)
        g.set('CSav', g.castout(c))
    def cmk_():
        c = g.cast(g.call(GS + ':CreateSaveGameObject', SaveGameClass=CSVP)['ReturnValue'], CSVc, 'SaveGame', unreal.SaveGame)
        g.set('CSav', g.castout(c))
    g.IF(g.call(GS + ':DoesSaveGameExist', SlotName=g.get('CarSlot'), UserIndex=0)['ReturnValue'], cld_, cmk_)
    def cset_():
        g.set('CarLvl', g.pure(KM + ':Clamp', Value=g.oget(g.get('CSav'), 'CareerLvl', CSVP), Min=0, Max=8)); g.set('CarBon', g.oget(g.get('CSav'), 'CareerBon', CSVP))
        g.call(KS + ':PrintString', InString=cat(g, '[career] loaded slot ', g.get('CarSlot'), ' lvl ', i2s(g, g.get('CarLvl')), ' bon ', i2s(g, g.get('CarBon'))), bPrintToScreen=False, bPrintToLog=True)
    g.IF(g.pure(KS + ':IsValid', Object=g.get('CSav')), cset_)
    g = h_cwrite
    def cwr_():
        g.oset(g.get('CSav'), 'CareerLvl', g.get('CarLvl'), CSVP); g.oset(g.get('CSav'), 'CareerBon', g.get('CarBon'), CSVP)
        g.call(GS + ':SaveGameToSlot', SaveGameObject=g.get('CSav'), SlotName=g.get('CarSlot'), UserIndex=0)
        g.call(KS + ':PrintString', InString=cat(g, '[career] written slot ', g.get('CarSlot'), ' lvl ', i2s(g, g.get('CarLvl')), ' bon ', i2s(g, g.get('CarBon'))), bPrintToScreen=False, bPrintToLog=True)
    g.IF(g.pure(KS + ':IsValid', Object=g.get('CSav')), cwr_)
    # S25 F: controls persistence - BP_ControlsSave in slot 'SharkControls' (Saved/SaveGames/SharkControls.sav), never the SharkSave slot
    g = h_ctlload
    def ctld_():
        c = g.cast(g.call(GS + ':LoadGameFromSlot', SlotName=DL25.SLOT, UserIndex=0)['ReturnValue'], CTc, 'SaveGame', unreal.SaveGame)
        g.set('CtlSav', g.castout(c))
    g.IF(g.call(GS + ':DoesSaveGameExist', SlotName=DL25.SLOT, UserIndex=0)['ReturnValue'], ctld_)
    def ctlset_():
        k_ = g.pure(KA + ':Array_Find', TargetArray=g.get('KeyNames'), ItemToFind=g.oget(g.get('CtlSav'), 'FlashKey', CTP))
        g.IF(g.expr('k >= 0', k=k_), lambda: g.set('FlashIdx', k_))
    g.IF(g.pure(KS + ':IsValid', Object=g.get('CtlSav')), ctlset_)
    g.call(KS + ':PrintString', InString=cat(g, '[controls] flashlight key ', aget(g, 'KeyNames', g.get('FlashIdx'))), bPrintToScreen=False, bPrintToLog=True)
    g = h_ctlwrite
    def ctlmk_():
        c = g.cast(g.call(GS + ':CreateSaveGameObject', SaveGameClass=CTP)['ReturnValue'], CTc, 'SaveGame', unreal.SaveGame)
        g.set('CtlSav', g.castout(c))
    g.IF(g.expr('!v', v=g.pure(KS + ':IsValid', Object=g.get('CtlSav'))), ctlmk_)
    g.oset(g.get('CtlSav'), 'FlashKey', aget(g, 'KeyNames', g.get('FlashIdx')), CTP)
    g.call(GS + ':SaveGameToSlot', SaveGameObject=g.get('CtlSav'), SlotName=DL25.SLOT, UserIndex=0)
    g.call(KS + ':PrintString', InString=cat(g, '[controls] written flashlight key ', aget(g, 'KeyNames', g.get('FlashIdx'))), bPrintToScreen=False, bPrintToLog=True)
    g = h_crec
    def cix_(): return g.oget(g.get('GM'), 'CareerIdx', GCP)
    def crw_():
        g.set('CarLvl', g.pure(KM + ':Max', A=g.get('CarLvl'), B=g.expr('c + 1', c=cix_())))
        g.IF(g.oget(g.get('GM'), 'BonusFound', GCP), lambda: g.set('CarBon', g.pure(KM + ':Or_IntInt', A=g.get('CarBon'), B=aget(g, 'CarBonM', cix_()))))
        g.call(HCP + ':WriteCareer')
        g.call(KS + ':PrintString', InString=cat(g, '[career] mission ', i2s(g, cix_()), ' accomplished, career ', i2s(g, g.get('CarLvl')), ' bonuses ', i2s(g, g.get('CarBon'))), bPrintToScreen=False, bPrintToLog=True)
    g.IF(g.expr('(c >= 0) && s && v', c=cix_(), s=g.oget(g.get('GM'), 'Success', GCP), v=g.pure(KS + ':IsValid', Object=g.get('CSav'))), crw_)
    g.IF(g.expr('(c >= 0) && !s', c=cix_(), s=g.oget(g.get('GM'), 'Success', GCP)), lambda: g.call(KS + ':PrintString', InString=cat(g, '[career] mission ', i2s(g, cix_()), ' failed - career unchanged ', i2s(g, g.get('CarLvl')), ' bonuses ', i2s(g, g.get('CarBon'))), bPrintToScreen=False, bPrintToLog=True))
    g = h_eqfix   # C1 career + R25: out-of-range/removed mod gear or locked selection safely falls back to the first valid item of its tab
    def fixc_(c):
        def pick_(k):
            e_ = aget(g, 'EqSlot', g.expr('c * 18 + k', c=c, k=k))
            g.IF(g.expr('(e >= 0) && !EqFixD && ok', e=e_, ok=eqok(e_)), lambda: (g.call(KA + ':Array_Set', TargetArray=g.get('EqSel'), Index=c, Item=e_, bSizeToFit=False), g.set('EqFixD', True)))
        g.set('EqFixD', False)
        cur_e_ = aget(g, 'EqSel', c)
        n_eq_ = g.pure(KA + ':Array_Length', TargetArray=g.get('EqCat'))
        def chk_cur_e_():
            g.IF(g.expr('(ec == c) && ok', ec=aget(g, 'EqCat', cur_e_), c=c, ok=eqok(cur_e_)), lambda: g.set('EqFixD', True))
        g.IF(g.expr('(e >= 0) && (e < n)', e=cur_e_, n=n_eq_), chk_cur_e_)
        g.IF(g.expr('!EqFixD'), lambda: g.FOR(0, 17, pick_))
    g.FOR(0, 3, fixc_)
    g = _gb
    on(4, [1], lambda: (g.call(HCP + ':ApplyGfx'), g.call(HCP + ':WriteSave'), go(0)()))  # OK applies, saves, back
    on(1, [11], go(13))  # Records screen (was stub msg)
    on(5, [1], go(0))
    for k_ in range(7):
        on(5, [30 + k_], lambda k_=k_: g.set('HelpTopic', k_))
    on(6, [1], go(0)); on(7, [3], go(0)); on(7, [8], msg('DIVER MODEL IS NOT AVAILABLE IN THIS BUILD'))
    on(7, [1], lambda: g.set('PaIdx', g.pure(KM + ':Percent_IntInt', A=g.expr('PaIdx + n - 1', n=g.pure(KA + ':Array_Length', TargetArray=g.get('PaName'))), B=g.pure(KA + ':Array_Length', TargetArray=g.get('PaName')))))   # fix36 mods
    on(7, [2], lambda: g.set('PaIdx', g.pure(KM + ':Percent_IntInt', A=g.expr('PaIdx + 1'), B=g.pure(KA + ':Array_Length', TargetArray=g.get('PaName')))))
    on(13, [3], go(0))
    MM = '/Game/Shark/Maps/L_MainMenu'
    on(10, [2], lambda: (g.call(HCP + ':Resume'), g.call(GS + ':OpenLevel', LevelName=MM, bAbsolute=True, Options='')))
    on(10, [3], lambda: g.call(HCP + ':Resume'))
    lvl = lambda: g.call(GS + ':GetCurrentLevelName', bRemovePrefixString=True)['ReturnValue']
    on(12, [2, 9, 11], lambda: (g.call(GS + ':SetGamePaused', bPaused=False), g.call(GS + ':OpenLevel', LevelName=MM, bAbsolute=True, Options='')))
    def retry():
        # same level, same loadout: the hunt options this mission was started with (always force ?hunt)
        op = g.pure(KStr + ':RightChop', SourceString=g.oget(g.get('GM'), 'OptionsString', '/Script/Engine.GameModeBase'), Count=1)
        op2 = g.pure(KM + ':SelectString', A=op, B='hunt', bPickA=g.pure(GS + ':HasOption', Options=g.oget(g.get('GM'), 'OptionsString', '/Script/Engine.GameModeBase'), InKey='hunt'))
        g.call(KS + ':PrintString', InString=cat(g, '[retry] ', lvl(), ' ', op2), bPrintToScreen=False, bPrintToLog=True)
        g.call(GS + ':SetGamePaused', bPaused=False)
        g.call(GS + ':OpenLevel', LevelName=lvl(), bAbsolute=True, Options=op2)
    on(12, [3], retry)
    # SUCC19 NEXT: back to the career mission screen with the next unlocked mission picked (menu reads ?carnext)
    on(12, [10], lambda: (g.call(KS + ':PrintString', InString='[succ] next mission', bPrintToScreen=False, bPrintToLog=True), g.call(GS + ':SetGamePaused', bPaused=False), g.call(GS + ':OpenLevel', LevelName=MM, bAbsolute=True, Options='carnext=1')))
    # ---- DrawMenu
    g = h_menu
    g.set('OX', g.expr('(VW - 1024.0*SX) / 2.0')); g.set('OY', g.expr('(VH - 768.0*SY) / 2.0'))
    # no opaque fill when the live menu scene runs behind (original: translucent menu glass over maps/map_ui); dark fill otherwise
    g.IF(g.expr('(Screen <= 8) && (MenuTot <= 0.0)'), lambda: g.call(HUDP + ':DrawRect', RectColor=g.pure(KM + ':MakeColor', R=0.02, G=0.06, B=0.12, A=1.0),
                                                ScreenX=0.0, ScreenY=0.0, ScreenW=g.get('VW'), ScreenH=g.get('VH')))
    def draw_sbg75(tex_):   # CAND75 UW: extend outermost 2 px edge of full-screen menu glass across sidebars (0..OX and OX+1024*SX..VW) with exact abutment (no overlap hairline); original 1024x768 art untouched
        def bars75_():
            tc_ = g.pure(KM + ':MakeColor', R=1.0, G=1.0, B=1.0, A=1.0)
            g.call(HUDP + ':DrawTexture', Texture=tex_, ScreenX=0.0, ScreenY=g.get('OY'), ScreenW=g.get('OX'), ScreenH=g.expr('768.0*SY'), TextureU=0.0, TextureV=0.0, TextureUWidth=0.002, TextureVHeight=1.0, TintColor=tc_, BlendMode='BLEND_Translucent', Scale=1.0)
            g.call(HUDP + ':DrawTexture', Texture=tex_, ScreenX=g.expr('OX + 1024.0*SX'), ScreenY=g.get('OY'), ScreenW=g.expr('VW - (OX + 1024.0*SX)'), ScreenH=g.expr('768.0*SY'), TextureU=0.998, TextureV=0.0, TextureUWidth=0.002, TextureVHeight=1.0, TintColor=tc_, BlendMode='BLEND_Translucent', Scale=1.0)
        g.IF(g.expr('(Screen <= 8) && (OX > 0.5)'), bars75_)
        im(g, tex_, 0.0, 0.0, 1024.0, 768.0)
    g.IF(g.expr('(Screen == 8) && (GameMode == 1) && v', v=g.pure(KS + ':IsValid', Object=g.get('EnhBgTex'))),   # ENH19b: all category pages
         lambda: draw_sbg75(g.get('EnhBgTex')), lambda: draw_sbg75(aget(g, 'ScreenBG', g.get('Screen'))))   # ENH19 + CAND75
    # R32+R33 Native Ocean-Glass Main Menu Mode Badge (centered cleanly inside T_R32_GlassBtn!)
    def mmenu_polish31():
        im(g, g.get('R32BtnTex'), 768.0, 682.0, 994.0, 718.0, c=(1.0, 1.0, 1.0, 0.94))
        tx(g, g.pure(KM + ':SelectString', A='MODE: ENHANCED', B='MODE: ORIGINAL', bPickA=g.expr('GameMode == 1')), 776.0, 694.0, 210.0, 0.31, 1, (0.94, 0.98, 1.0, 0.96), 1.2)
    g.IF(g.expr('Screen == 0'), mmenu_polish31)
    # credits (ui/mcredits.scr): the whole credits column scrolls up from below the screen, then repeats
    def credits():
        g.IF(g.expr('(Now - CredT0) * 45.0 > 4468.0'), lambda: g.set('CredT0', g.get('Now')))
        y0 = g.expr('768.0 - (Now - CredT0) * 45.0')
        im(g, g.get('CredTex'), 0.0, y0, 1024.0, g.expr('y + 3700.0', y=y0))
    g.IF(g.expr('Screen == 6'), credits)
    def apply_look_live28(g_):
        def do_lk_():
            g_.oset(g_.get('DiverRef'), 'MouseSens', g_.get('LookSens28'), DCP)
            g_.oset(g_.get('DiverRef'), 'InvertY28', g_.expr('InvertY28 != 0'), DCP)
            g_.set('LookSync28', True)
        g_.IF(g_.pure(KS + ':IsValid', Object=g_.get('DiverRef')), do_lk_)
    def draw_bri_slider(y, label, var_name, drag_id, lx, lw, mx_m, bx, bw, px_p, vx, min_v=0.50, max_v=2.00, gp_foc=None, on_chg=None):
        # R22/R28: Interactive smooth live-preview slider row (Mouse drag/click + native Xbox Left/Right!)
        rng_v = round(max_v - min_v, 4)
        lmb_sl = g.pure('/Script/Engine.PlayerController:IsInputKeyDown', self=g.pure(GS + ':GetPlayerController', PlayerIndex=0), Key='LeftMouseButton')
        in_row = g.expr('(MX >= q_x - 8.0) && (MX <= q_v + 62.0) && (MY >= q_y - 3.0) && (MY <= q_y + 23.0)', q_x=lx, q_v=vx, q_y=y)
        foc_ = g.expr('a || b', a=in_row, b=gp_foc) if gp_foc is not None else in_row
        in_m = g.expr('(MX >= q_x) && (MX <= q_x + 24.0) && (MY >= q_y - 2.0) && (MY <= q_y + 22.0)', q_x=mx_m, q_y=y)
        in_b = g.expr('(MX >= q_x - 3.0) && (MX <= q_x + q_w + 3.0) && (MY >= q_y - 3.0) && (MY <= q_y + 23.0)', q_x=bx, q_w=bw, q_y=y)
        in_p = g.expr('(MX >= q_x) && (MX <= q_x + 24.0) && (MY >= q_y - 2.0) && (MY <= q_y + 22.0)', q_x=px_p, q_y=y)
        chg_fn = on_chg if on_chg is not None else (lambda: apply_bri_live(g))
        def step_v(delta):
            nv_ = g.pure(KM + ':FClamp', Value=g.expr('q_r * 0.05', q_r=g.pure(KM + ':Round', A=g.expr('(q_v + q_d) * 20.0', q_v=g.get(var_name), q_d=delta))), Min=min_v, Max=max_v)
            g.set(var_name, nv_); chg_fn(); g.call(HCP + ':WriteSave'); g.play(SND('int_click'), 0.25)
        def set_bar():
            pp_ = g.pure(KM + ':FClamp', Value=g.expr('(MX - q_x) / q_w', q_x=bx, q_w=bw), Min=0.0, Max=1.0)
            nv_ = g.pure(KM + ':FClamp', Value=g.expr('q_r * 0.01', q_r=g.pure(KM + ':Round', A=g.expr('(%.4f + q_p * %.4f) * 100.0' % (min_v, rng_v), q_p=pp_))), Min=min_v, Max=max_v)
            g.set(var_name, nv_); chg_fn()
        g.IF(g.expr('Click && q_im', q_im=in_m), lambda: step_v(-0.05))
        g.IF(g.expr('Click && q_ip', q_ip=in_p), lambda: step_v(0.05))
        g.IF(g.expr('Click && q_ib', q_ib=in_b), lambda: (g.set('SetDragI', drag_id), set_bar(), g.play(SND('int_click'), 0.20)))
        g.IF(g.expr('(SetDragI == %d) && q_lm' % drag_id, q_lm=lmb_sl), set_bar)
        g.IF(g.expr('(SetDragI == %d) && !q_lm' % drag_id, q_lm=lmb_sl), lambda: (g.set('SetDragI', -1), g.call(HCP + ':WriteSave')))
        if gp_foc is not None:
            g.IF(g.expr('q_f && (GPAdj28 < 0)', q_f=gp_foc), lambda: step_v(-0.05))
            g.IF(g.expr('q_f && (GPAdj28 > 0)', q_f=gp_foc), lambda: step_v(0.05))
        # Subtle focus highlight + crisp label, [-], track + fill + thumb, [+], and % value
        def hl_sl():
            g.call(HUDP + ':DrawRect', RectColor=g.pure(KM + ':MakeColor', R=0.06, G=0.18, B=0.28, A=0.34), ScreenX=g.expr('OX + (q_x - 8.0)*SX', q_x=lx), ScreenY=g.expr('OY + (q_y - 2.0)*SY', q_y=y), ScreenW=g.expr('(q_v - q_x + 70.0)*SX', q_v=vx, q_x=lx), ScreenH=g.expr('24.0*SY'))
            g.call(HUDP + ':DrawRect', RectColor=g.pure(KM + ':MakeColor', R=0.32, G=0.84, B=0.96, A=0.90), ScreenX=g.expr('OX + (q_x - 8.0)*SX', q_x=lx), ScreenY=g.expr('OY + (q_y - 2.0)*SY', q_y=y), ScreenW=g.expr('2.5*SX'), ScreenH=g.expr('24.0*SY'))
        g.IF(foc_, hl_sl)
        tx(g, label, lx, y, lw, 0.45, 0, (0.76, 0.90, 1.0, 1.0), 1.5)
        im(g, g.get('R32PillTex'), mx_m, g.expr('q_y + 1.0', q_y=y), g.expr('q_x + 24.0', q_x=mx_m), g.expr('q_y + 20.0', q_y=y), c=(1.0, g.pure(KM + ':SelectFloat', A=0.90, B=1.0, bPickA=in_m), g.pure(KM + ':SelectFloat', A=0.46, B=1.0, bPickA=in_m), 0.96))
        tx(g, '-', mx_m, g.expr('q_y + 1.0', q_y=y), 24.0, 0.48, 1, (1.0, 1.0, 1.0, 1.0), 1.0)
        pct_ = g.pure(KM + ':FClamp', Value=g.expr('(q_v - %.4f) / %.4f' % (min_v, rng_v), q_v=g.get(var_name)), Min=0.0, Max=1.0)
        g.call(HUDP + ':DrawRect', RectColor=g.pure(KM + ':MakeColor', R=0.04, G=0.09, B=0.15, A=0.95), ScreenX=g.expr('OX + q_x*SX', q_x=bx), ScreenY=g.expr('OY + (q_y + 4.0)*SY', q_y=y), ScreenW=g.expr('q_w*SX', q_w=bw), ScreenH=g.expr('13.0*SY'))
        g.call(HUDP + ':DrawRect', RectColor=g.pure(KM + ':MakeColor', R=0.20, G=0.78, B=0.96, A=0.96), ScreenX=g.expr('OX + (q_x + 1.0)*SX', q_x=bx), ScreenY=g.expr('OY + (q_y + 5.0)*SY', q_y=y), ScreenW=g.expr('(q_w - 2.0)*SX*q_p', q_w=bw, q_p=pct_), ScreenH=g.expr('11.0*SY'))
        g.call(HUDP + ':DrawRect', RectColor=g.pure(KM + ':MakeColor', R=1.0, G=0.92, B=0.30, A=1.0), ScreenX=g.expr('OX + (q_x - 1.0 + (q_w - 3.0) * q_p)*SX', q_x=bx, q_w=bw, q_p=pct_), ScreenY=g.expr('OY + (q_y + 1.0)*SY', q_y=y), ScreenW=g.expr('5.0*SX'), ScreenH=g.expr('19.0*SY'))
        im(g, g.get('R32PillTex'), px_p, g.expr('q_y + 1.0', q_y=y), g.expr('q_x + 24.0', q_x=px_p), g.expr('q_y + 20.0', q_y=y), c=(1.0, g.pure(KM + ':SelectFloat', A=0.90, B=1.0, bPickA=in_p), g.pure(KM + ':SelectFloat', A=0.46, B=1.0, bPickA=in_p), 0.96))
        tx(g, '+', px_p, g.expr('q_y + 1.0', q_y=y), 24.0, 0.48, 1, (1.0, 1.0, 1.0, 1.0), 1.0)
        tx(g, cat(g, i2s(g, g.pure(KM + ':Round', A=g.expr('q_v * 100.0', q_v=g.get(var_name)))), '%'), vx, g.expr('q_y + 1.0', q_y=y), 62.0, 0.44, 1, (1.0, 1.0, 1.0, 1.0), 1.2)
    def xb_g(g_, idx, x, y, sz=20.0):
        u_ = (idx % 4) * 0.25; v_ = (idx // 4) * 0.5
        g_.IF(g_.pure(KS + ':IsValid', Object=g_.get('XboxGlyphTex')),
              lambda: im(g_, g_.get('XboxGlyphTex'), x, y, g_.expr('q_x + %.1f' % sz, q_x=x), g_.expr('q_y + %.1f' % sz, q_y=y), u_, v_, 0.25, 0.5))
    def settings():
        def row_hl28(y, h, foc):
            def do_hl_():
                g.call(HUDP + ':DrawRect', RectColor=g.pure(KM + ':MakeColor', R=0.08, G=0.20, B=0.30, A=0.42), ScreenX=g.expr('OX + 422.0*SX'), ScreenY=g.expr('OY + (q_y - 2.0)*SY', q_y=y), ScreenW=g.expr('480.0*SX'), ScreenH=g.expr('q_h*SY', q_h=h))
                g.call(HUDP + ':DrawRect', RectColor=g.pure(KM + ':MakeColor', R=0.98, G=0.84, B=0.22, A=0.95), ScreenX=g.expr('OX + 422.0*SX'), ScreenY=g.expr('OY + (q_y - 2.0)*SY', q_y=y), ScreenW=g.expr('3.0*SX'), ScreenH=g.expr('q_h*SY', q_h=h))
            g.IF(foc, do_hl_)
        def gfx():
            def row(ridx, y, label, valexpr, cycle, cycle_prev=None):
                ins = g.expr('(MX >= 420.0) && (MX <= 900.0) && (MY >= y) && (MY <= y + 25.0)', y=y)
                gpf = g.expr('GPMode27 && (SetRow28 == %d)' % ridx)
                row_hl28(y, 25.0, g.expr('a || b', a=ins, b=gpf))
                fwd_ = g.expr('(ins && Click) || (gpf && (GPAFire28 || (GPAdj28 > 0)))', ins=ins, gpf=gpf)
                g.IF(fwd_, lambda: (cycle(), g.play(SND('int_click'), 0.22)))
                if cycle_prev is not None:
                    g.IF(g.expr('gpf && (GPAdj28 < 0)', gpf=gpf), lambda: (cycle_prev(), g.play(SND('int_click'), 0.22)))
                else:
                    g.IF(g.expr('gpf && (GPAdj28 < 0)', gpf=gpf), lambda: (cycle(), g.play(SND('int_click'), 0.22)))
                tx(g, label, 430.0, y, 200.0, 0.46, 0, (0.7, 0.85, 1.0, 1.0), 1.8)
                tx(g, valexpr, 640.0, y, 250.0, 0.46, 0, (1.0, 1.0, 1.0, 1.0), 1.8)
            rlab0 = res60(g)   # UW60
            rlab = g.pure(KM + ':SelectString', A=cat(g, 'NATIVE ', rlab0), B=rlab0, bPickA=g.expr('GfxRes == 9'))   # NATIVE61
            wlab = g.pure(KM + ':SelectString', A='FULLSCREEN', B=g.pure(KM + ':SelectString', A='WINDOWED', B='BORDERLESS', bPickA=g.expr('GfxWin == 1')), bPickA=g.expr('GfxWin == 0'))
            qlab = g.pure(KM + ':SelectString', A='LOW', B=g.pure(KM + ':SelectString', A='MEDIUM', B=g.pure(KM + ':SelectString', A='HIGH', B='EPIC', bPickA=g.expr('GfxQual <= 2')), bPickA=g.expr('GfxQual <= 1')), bPickA=g.expr('GfxQual == 0'))
            # GM28 (author): GAME MODE at the top of Graphics (SharkSave GameMode 0 Original / 1 Enhanced)
            def gmode_():
                g.set('GameMode', g.expr('1 - GameMode')); g.set('PaPrev', -1); g.call(HCP + ':WriteSave'); g.play(SND('int_click'))
                g.IF(g.expr('GameMode == 1'), msg('GAME MODE: ENHANCED - TAKES EFFECT ON YOUR NEXT DIVE'), msg('GAME MODE: ORIGINAL - TAKES EFFECT ON YOUR NEXT DIVE'))
                g.call(KS + ':PrintString', InString=cat(g, '[gamemode] set ', i2s(g, g.get('GameMode'))), bPrintToScreen=False, bPrintToLog=True)
            gins_ = g.expr('(MX >= 420.0) && (MX <= 900.0) && (MY >= y) && (MY <= y + 26.0)', y=198.0)   # UILAYOUT C1 (was 220)
            gpf0_ = g.expr('GPMode27 && (SetRow28 == 0)')
            row_hl28(198.0, 26.0, g.expr('a || b', a=gins_, b=gpf0_))
            g.IF(g.expr('(ins && Click) || (gpf && (GPAFire28 || (GPAdj28 != 0)))', ins=gins_, gpf=gpf0_), gmode_)
            tx(g, 'GAME MODE', 430.0, 198.0, 200.0, 0.48, 0, (1.0, 0.88, 0.12, 1.0), 1.8)
            tx(g, g.pure(KM + ':SelectString', A='ENHANCED', B='ORIGINAL', bPickA=g.expr('GameMode == 1')), 640.0, 198.0, 250.0, 0.48, 0, (1.0, 0.88, 0.12, 1.0), 1.8)
            tx(g, 'TAKES EFFECT ON YOUR NEXT DIVE', 430.0, 222.0, 460.0, 0.40, 0, (0.7, 0.85, 1.0, 1.0), 1.8)
            row(1, 246.0, 'RESOLUTION', rlab,
                lambda: g.set('GfxRes', g.pure(KM + ':Percent_IntInt', A=g.expr('GfxRes + 1'), B=10)),
                lambda: g.set('GfxRes', g.pure(KM + ':Percent_IntInt', A=g.expr('GfxRes + 9'), B=10)))
            row(2, 272.5, 'WINDOW MODE', wlab,
                lambda: g.set('GfxWin', g.pure(KM + ':Percent_IntInt', A=g.expr('GfxWin + 1'), B=3)),
                lambda: g.set('GfxWin', g.pure(KM + ':Percent_IntInt', A=g.expr('GfxWin + 2'), B=3)))
            row(3, 299.0, 'QUALITY', qlab,
                lambda: g.set('GfxQual', g.pure(KM + ':Percent_IntInt', A=g.expr('GfxQual + 1'), B=4)),
                lambda: g.set('GfxQual', g.pure(KM + ':Percent_IntInt', A=g.expr('GfxQual + 3'), B=4)))
            row(4, 325.5, 'VSYNC', g.pure(KM + ':SelectString', A='ON', B='OFF', bPickA=g.expr('GfxVSync == 1')),
                lambda: g.set('GfxVSync', g.pure(KM + ':Percent_IntInt', A=g.expr('GfxVSync + 1'), B=2)))
            row(5, 352.0, 'FOV', cat(g, i2s(g, g.pure(KM + ':Round', A=g.get('GfxFOV'))), ' DEG'),
                lambda: g.set('GfxFOV', g.pure(KM + ':SelectFloat', A=70.0, B=g.expr('GfxFOV + 5.0'), bPickA=g.expr('GfxFOV + 5.0 > 100.0'))),
                lambda: g.set('GfxFOV', g.pure(KM + ':SelectFloat', A=100.0, B=g.expr('GfxFOV - 5.0'), bPickA=g.expr('GfxFOV - 5.0 < 70.0'))))
            # fix33: VIEW overlay (0 Original / 1 Goggles / 2 Vignette) - live (DrawGame reads GfxView each frame) and saved at once
            vlab = g.pure(KM + ':SelectString', A='ORIGINAL', B=g.pure(KM + ':SelectString', A='GOGGLES', B='VIGNETTE', bPickA=g.expr('GfxView == 1')), bPickA=g.expr('GfxView == 0'))
            row(6, 378.5, 'VIEW', vlab,
                lambda: (g.set('GfxView', g.pure(KM + ':Percent_IntInt', A=g.expr('GfxView + 1'), B=3)), g.call(HCP + ':WriteSave'),
                         g.call(KS + ':PrintString', InString=cat(g, '[view] set ', i2s(g, g.get('GfxView'))), bPrintToScreen=False, bPrintToLog=True)),
                lambda: (g.set('GfxView', g.pure(KM + ':Percent_IntInt', A=g.expr('GfxView + 2'), B=3)), g.call(HCP + ':WriteSave'),
                         g.call(KS + ':PrintString', InString=cat(g, '[view] set ', i2s(g, g.get('GfxView'))), bPrintToScreen=False, bPrintToLog=True)))
            # fix35: DLSS / FRAME GEN / DLSS 5 rows (applied with OK via ApplyGfx, saved in SharkSave)
            dlab = g.pure(KM + ':SelectString', A='OFF', B=g.pure(KM + ':SelectString', A='DLAA', B=g.pure(KM + ':SelectString', A='QUALITY', B=g.pure(KM + ':SelectString', A='BALANCED', B='PERFORMANCE', bPickA=g.expr('GfxDLSS == 3')), bPickA=g.expr('GfxDLSS == 2')), bPickA=g.expr('GfxDLSS == 1')), bPickA=g.expr('GfxDLSS == 0'))
            row(7, 405.0, 'DLSS', dlab,
                lambda: g.set('GfxDLSS', g.pure(KM + ':Percent_IntInt', A=g.expr('GfxDLSS + 1'), B=5)),
                lambda: g.set('GfxDLSS', g.pure(KM + ':Percent_IntInt', A=g.expr('GfxDLSS + 4'), B=5)))
            flab = g.pure(KM + ':SelectString', A='OFF', B=g.pure(KM + ':SelectString', A='2X', B=g.pure(KM + ':SelectString', A='3X', B='4X', bPickA=g.expr('GfxFG == 2')), bPickA=g.expr('GfxFG == 1')), bPickA=g.expr('GfxFG == 0'))
            row(8, 431.5, 'FRAME GEN', flab,
                lambda: g.set('GfxFG', g.pure(KM + ':Percent_IntInt', A=g.expr('GfxFG + 1'), B=4)),
                lambda: g.set('GfxFG', g.pure(KM + ':Percent_IntInt', A=g.expr('GfxFG + 3'), B=4)))
            # fix34: RTX EFFECTS (0 off / 1 on)
            row(9, 458.0, 'RTX EFFECTS', g.pure(KM + ':SelectString', A='ON', B='OFF', bPickA=g.expr('GfxRTX == 1')),
                lambda: (g.set('GfxRTX', g.pure(KM + ':Percent_IntInt', A=g.expr('GfxRTX + 1'), B=2)), g.call(HCP + ':ApplyRTX'), g.call(HCP + ':WriteSave')))
            # fix37 veg: VEGETATION 0 Default / 1 Dense / 2 More Dense
            glab = g.pure(KM + ':SelectString', A='DEFAULT', B=g.pure(KM + ':SelectString', A='DENSE', B='MORE DENSE', bPickA=g.expr('GfxVeg == 1')), bPickA=g.expr('GfxVeg == 0'))
            row(10, 484.5, 'VEGETATION', glab,
                lambda: (g.set('GfxVeg', g.pure(KM + ':Percent_IntInt', A=g.expr('GfxVeg + 1'), B=3)), g.call(HCP + ':WriteSave'), g.call(HCP + ':ApplyVeg')),
                lambda: (g.set('GfxVeg', g.pure(KM + ':Percent_IntInt', A=g.expr('GfxVeg + 2'), B=3)), g.call(HCP + ':WriteSave'), g.call(HCP + ':ApplyVeg')))
            # fix45 fish: FISH DENSITY 0 Original / 1 Dense / 2 More Dense
            flab45 = g.pure(KM + ':SelectString', A='ORIGINAL', B=g.pure(KM + ':SelectString', A='DENSE', B='MORE DENSE', bPickA=g.expr('GfxFish == 1')), bPickA=g.expr('GfxFish == 0'))
            row(11, 511.0, 'FISH DENSITY', flab45,
                lambda: (g.set('GfxFish', g.pure(KM + ':Percent_IntInt', A=g.expr('GfxFish + 1'), B=3)), g.call(HCP + ':WriteSave'), g.call(HCP + ':ApplyFish')),
                lambda: (g.set('GfxFish', g.pure(KM + ':Percent_IntInt', A=g.expr('GfxFish + 2'), B=3)), g.call(HCP + ':WriteSave'), g.call(HCP + ':ApplyFish')))
            g.IF(g.expr('!GPMode27'), lambda: tx(g, 'CLICK TO CYCLE OPTIONS - OK APPLIES ALL', 430.0, 612.0, 470.0, 0.40, 0, (1.0, 0.85, 0.2, 1.0), 1.8))
        def sound():
            tx(g, 'SOUND: USE SYSTEM VOLUME', 430.0, 250.0, 400.0, 0.5, 0, (1.0, 1.0, 1.0, 1.0), 2.0)
            tx(g, 'MENU / HUNT THEMES PLAY IN-GAME', 430.0, 280.0, 400.0, 0.42, 0, (0.7, 0.85, 1.0, 1.0), 2.0)
        def controls():
            tx(g, 'WASD MOVE   MOUSE LOOK   ESC/P PAUSE   F3 SHOT', 430.0, 206.0, 470.0, 0.42, 0, (1.0, 1.0, 1.0, 1.0), 1.5)
            tx(g, g.pure(KM + ':SelectString', A='LMB FIRE   RMB ZOOM/KNIFE   B TOOL   F1 OBJ', B='LMB FIRE   RMB ZOOM/KNIFE   B BAIT   F1 OBJ', bPickA=g.expr('GameMode == 1')), 430.0, 232.0, 470.0, 0.42, 0, (1.0, 1.0, 1.0, 1.0), 1.5)
            # R28 Native Look Sensitivity & Invert Y (applies to Mouse + Xbox Right Stick!)
            draw_bri_slider(266.0, 'LOOK SENSITIVITY', 'LookSens28', 4, 430.0, 180.0, 616.0, 646.0, 160.0, 812.0, 840.0, min_v=0.30, max_v=2.50, gp_foc=g.expr('GPMode27 && (SetRow28 == 0)'), on_chg=lambda: apply_look_live28(g))
            def krow(y, label, valexpr, col, foc=None):
                if foc is not None: row_hl28(y, 26.0, foc)
                tx(g, label, 430.0, y, 200.0, 0.46, 0, (0.7, 0.85, 1.0, 1.0), 1.8)
                tx(g, valexpr, 640.0, y, 250.0, 0.46, 0, col, 1.8)
            def ins_(y): return g.expr('(MX >= 420.0) && (MX <= 900.0) && (MY >= y) && (MY <= y + 26.0)', y=y)
            iv_in = ins_(296.0); iv_gp = g.expr('GPMode27 && (SetRow28 == 1)')
            g.IF(g.expr('((a && Click) || (b && (GPAFire28 || (GPAdj28 != 0)))) && !BindWait', a=iv_in, b=iv_gp),
                 lambda: (g.set('InvertY28', g.expr('1 - InvertY28')), apply_look_live28(g), g.call(HCP + ':WriteSave'), g.play(SND('int_click'), 0.25)))
            krow(296.0, 'INVERT LOOK Y', g.pure(KM + ':SelectString', A='ON', B='OFF', bPickA=g.expr('InvertY28 == 1')), (1.0, 1.0, 1.0, 1.0), g.expr('a || b', a=iv_in, b=iv_gp))
            # S25 F: rebindable flashlight key
            fl_in = ins_(326.0); fl_gp = g.expr('GPMode27 && (SetRow28 == 2)')
            g.IF(g.expr('((a && Click) || (b && GPAFire28)) && !BindWait', a=fl_in, b=fl_gp), lambda: (g.set('BindWait', True), msg('PRESS A KEY FOR THE FLASHLIGHT - ESC CANCELS')()))
            krow(326.0, 'FLASHLIGHT', g.pure(KM + ':SelectString', A='PRESS A KEY...', B=aget(g, 'KeyLbl', g.get('FlashIdx')), bPickA=g.get('BindWait')), (1.0, 1.0, 1.0, 1.0), g.expr('a || b', a=fl_in, b=fl_gp))
            krow(354.0, 'SCREENSHOT', 'F3  (ANYTIME)', (0.72, 0.94, 1.0, 1.0))
            rs_in = ins_(384.0); rs_gp = g.expr('GPMode27 && (SetRow28 == 3)')
            g.IF(g.expr('((a && Click) || (b && GPAFire28)) && !BindWait', a=rs_in, b=rs_gp),
                 lambda: (g.set('FlashIdx', int(DL_DEF)), g.set('LookSens28', 1.0), g.set('InvertY28', 0), apply_look_live28(g), g.call(HCP + ':WriteControls'), g.call(HCP + ':WriteSave'), g.play(SND('int_click'), 0.25), msg('CONTROLS RESET TO DEFAULTS')()))
            krow(384.0, 'RESET CONTROLS', 'DEFAULT KEYS & AIM', (1.0, 1.0, 1.0, 1.0), g.expr('a || b', a=rs_in, b=rs_gp))
            # R30 Native Visual Xbox Controller Layout Diagram (overlaid directly in Settings -> Controls!)
            g.IF(g.pure(KS + ':IsValid', Object=g.get('XboxDiagTex')),
                 lambda: im(g, g.get('XboxDiagTex'), 422.0, 412.0, 906.0, 676.0))
            def cap_():
                pcm_ = g.pure(GS + ':GetPlayerController', PlayerIndex=0)
                def jp_(k): return g.pure('/Script/Engine.PlayerController:WasInputKeyJustPressed', self=pcm_, Key=k)
                for i_, (k_, l_) in enumerate(DL25.KEYS):
                    g.IF(jp_(k_), lambda i_=i_, l_=l_: (g.set('FlashIdx', i_), g.set('BindWait', False), g.call(HCP + ':WriteControls'), msg('FLASHLIGHT KEY: ' + l_)()))
                g.IF(jp_(DL25.RESERVED_G), msg('KEY RESERVED - PICK ANOTHER KEY'))
                for k_ in DL25.IN_USE: g.IF(jp_(k_), msg('KEY ALREADY IN USE - PICK ANOTHER KEY'))
                g.IF(g.expr('e || b', e=jp_('Escape'), b=jp_('Gamepad_FaceButton_Right')), lambda: (g.set('BindWait', False), msg('FLASHLIGHT KEY UNCHANGED')()))
            g.IF(g.get('BindWait'), cap_)
        def perf():
            pqlab_ = g.pure(KM + ':SelectString', A='LOW', B=g.pure(KM + ':SelectString', A='MEDIUM', B=g.pure(KM + ':SelectString', A='HIGH', B='EPIC', bPickA=g.expr('GfxQual <= 2')), bPickA=g.expr('GfxQual <= 1')), bPickA=g.expr('GfxQual == 0'))
            tx(g, 'EFFECTS / VIEW DISTANCE', 430.0, 248.0, 440.0, 0.5, 0, (1.0, 1.0, 1.0, 1.0), 2.0)
            tx(g, cat(g, 'FOLLOW QUALITY PRESET: ', pqlab_), 430.0, 278.0, 440.0, 0.44, 0, (0.7, 0.85, 1.0, 1.0), 2.0)
            # R34: Frosted ocean-glass Developer Settings [F8] toggle card (default OFF; players can enable to customize & save per-map presets!)
            im(g, g.get('R32TipTex'), 420.0, 316.0, 898.0, 468.0, c=(1.0, 1.0, 1.0, 0.96))
            dm_in = g.expr('(MX >= 424.0) && (MX <= 894.0) && (MY >= 324.0) && (MY <= 366.0)')
            dm_gp = g.expr('GPMode27 && (SetRow28 == 0)')
            dm_foc = g.expr('a || b', a=dm_in, b=dm_gp)
            row_hl28(328.0, 36.0, dm_foc)
            def tog_dm34():
                g.set('DevMenu34', g.expr('1 - DevMenu34'))
                g.call(HCP + ':WriteSave')
                g.play(SND('int_click'), 0.30)
                g.IF(g.expr('DevMenu34 == 1'), msg('DEVELOPER SETTINGS [F8]: ENABLED'), msg('DEVELOPER SETTINGS [F8]: DISABLED'))
            g.IF(g.expr('(a && Click) || (b && (GPAFire28 || (GPAdj28 != 0)))', a=dm_in, b=dm_gp), tog_dm34)
            tx(g, 'DEVELOPER SETTINGS [F8]', 438.0, 336.0, 290.0, 0.40, 1, (1.0, 0.88, 0.24, 1.0), 1.3)
            dm_on = g.expr('DevMenu34 == 1')
            im(g, g.get('R32PillTex'), 742.0, 330.0, 876.0, 360.0,
               c=(g.pure(KM + ':SelectFloat', A=0.52, B=1.0, bPickA=dm_on),
                  g.pure(KM + ':SelectFloat', A=1.0, B=0.54, bPickA=dm_on),
                  g.pure(KM + ':SelectFloat', A=0.78, B=0.52, bPickA=dm_on), 0.96))
            tx(g, g.pure(KM + ':SelectString', A='ENABLED', B='DISABLED', bPickA=dm_on), 746.0, 338.0, 126.0, 0.34, 1, (1.0, 1.0, 1.0, 1.0), 1.1)
            tx(g, 'PRESS F8 IN-GAME TO TUNE VISUALS & SAVE YOUR OWN', 438.0, 378.0, 444.0, 0.31, 1, (0.90, 0.96, 1.0, 1.0), 1.1)
            tx(g, 'CUSTOM PER-MAP PRESETS (F9 SAVE / BKSP RESET).', 438.0, 400.0, 444.0, 0.31, 1, (0.90, 0.96, 1.0, 1.0), 1.1)
            tx(g, 'DEFAULT PRESETS USE THE AUTHOR TUNED MAP SETTINGS.', 438.0, 424.0, 444.0, 0.30, 0, (0.74, 0.88, 0.98, 1.0), 1.0)
            # R32: Native frosted ocean-glass pointer card (shark customization lives in Random Mission!)
            im(g, g.get('R32TipTex'), 420.0, 488.0, 898.0, 588.0, c=(1.0, 1.0, 1.0, 0.96))
            tx(g, 'CUSTOMIZE SHARKS', 438.0, 504.0, 444.0, 0.42, 1, (1.0, 0.88, 0.24, 1.0), 1.3)
            tx(g, 'CONFIGURED ON THE RANDOM MISSION SCREEN', 438.0, 534.0, 444.0, 0.34, 1, (0.90, 0.96, 1.0, 1.0), 1.1)
            tx(g, 'SET MIN/MAX SHARKS, SPECIES ON/OFF & QUANTITIES', 438.0, 556.0, 444.0, 0.30, 0, (0.74, 0.88, 0.98, 1.0), 1.0)
        g.IF(g.expr('SetTab == 0'), gfx)
        g.IF(g.expr('SetTab == 1'), sound)
        g.IF(g.expr('SetTab == 2'), controls)
        g.IF(g.expr('SetTab == 3'), perf)
        def set_tab_glyphs30():
            xb_g(g, 4, 108.0, 158.0, 24.0)
            xb_g(g, 5, 344.0, 158.0, 24.0)
            def set_gp_bar34():
                xb_g(g, 2, 430.0, 608.0, 22.0); tx(g, 'APPLY', 456.0, 612.0, 90.0, 0.40, 0, (1.0, 0.90, 0.25, 1.0), 1.6)
                g.IF(g.expr('SetTab == 0'), lambda: (xb_g(g, 3, 558.0, 608.0, 22.0), tx(g, 'DEFAULTS', 584.0, 612.0, 120.0, 0.40, 0, (1.0, 0.90, 0.25, 1.0), 1.6)))
                xb_g(g, 1, 718.0, 608.0, 22.0); tx(g, 'BACK', 744.0, 612.0, 90.0, 0.40, 0, (0.85, 0.94, 1.0, 1.0), 1.6)
            g.IF(g.expr('SetTab != 2'), set_gp_bar34)
        g.IF(g.get('GPMode27'), set_tab_glyphs30)
    g.IF(g.expr('(Screen != 4) || (SetTab != 2)'), lambda: g.set('BindWait', False))   # S25 F: leaving the controls tab cancels a pending key capture
    g.IF(g.expr('Screen == 4'), settings)
    LVN = ['TAHITI ISLAND', 'HAWAII WRECK', 'ROCK GATE', 'AFRICA REEF', 'CARIBIC REEF', 'MONTEREY REEF', 'PALAU REEF', 'CRACK CANYON',
           'AJANTA TEMPLE', 'AUSTRALIA REEF', 'CALIFORNIA BEACH', 'CARIBIC WRECK', 'CUBA CAVES', 'FLORIDA PLATFORM', 'MYSTERY', 'RHODOS TEMPLE']
    GOLD = (1.0, 0.85, 0.2, 1.0); WHITE = (1.0, 1.0, 1.0, 1.0); PALE = (0.7, 0.85, 1.0, 1.0)
    def svi(v_): return g.oget(g.get('Sav'), v_, SVP)
    def lvbest(i):
        b_ = g.pure(KA + ':Array_Get', TargetArray=svi('LevelBest'), Index=i)['Item']
        k_ = g.pure(KA + ':Array_Get', TargetArray=svi('LevelKills'), Index=i)['Item']
        return g.pure(KM + ':SelectString', A='-', B=cat(g, i2s(g, ftr(g, b_)), ' PTS  ', i2s(g, k_), ' KILLS'), bPickA=g.expr('(k == 0) && (b <= 0.0)', k=k_, b=b_))
    def records():
        tx(g, 'RECORDS', 277.0, 92.0, 470.0, 0.5, 2, GOLD, 1.0)
        def body_():
            tx(g, cat(g, 'HUNTS ', i2s(g, svi('Hunts')), '    SUCCESSFUL ', i2s(g, svi('Wins')), '    SHARKS KILLED ', i2s(g, svi('TotalKills'))), 277.0, 150.0, 470.0, 0.45, 0, WHITE, 2.0)
            for i in range(16):
                y = 196.0 + i * 26.0
                tx(g, LVN[i], 287.0, y, 230.0, 0.42, 0, PALE, 2.0)
                tx(g, lvbest(i), 517.0, y, 220.0, 0.42, 0, WHITE, 2.0)
        g.IF(g.pure(KS + ':IsValid', Object=g.get('Sav')), body_)
    def career():   # C1 career (ui/mcareer.scr): profile, career progress, achievements of the completed missions
        tx(g, 'DIVER', 519.0, 190.0, 362.0, 0.36, 1, WHITE, 2.0)
        tx(g, 'DIVER', 190.0, 430.0, 268.0, 0.38, 1, WHITE, 2.0)
        tx(g, cat(g, 'MISSIONS COMPLETED ', i2s(g, g.get('CarLvl')), ' / 8'), 142.0, 238.0, 364.0, 0.33, 1, GOLD, 1.2)
        nx_ = g.pure(KM + ':SelectString', A='CAREER COMPLETE', B=cat(g, 'NEXT MISSION: ', aget(g, 'CarTitle', g.pure(KM + ':Min', A=g.get('CarLvl'), B=7))), bPickA=g.expr('CarLvl >= 8'))   # R24: 8 stock career missions (SunkenCity hidden)
        tx(g, nx_, 142.0, 268.0, 364.0, 0.31, 0, PALE, 1.1)
        bt_ = [g.pure(KM + ':SelectInt', A=1, B=0, bPickA=g.expr('x != 0', x=g.pure(KM + ':And_IntInt', A=g.get('CarBon'), B=1 << k_))) for k_ in range(6)]   # R24: 6 secrets across 8 missions
        tx(g, cat(g, 'SECRETS FOUND ', i2s(g, g.expr('a + b + c + d + e + f', a=bt_[0], b=bt_[1], c=bt_[2], d=bt_[3], e=bt_[4], f=bt_[5])), ' / 6'), 142.0, 296.0, 364.0, 0.32, 0, PALE, 1.2)
        tx(g, 'ACHIEVEMENTS', 537.0, 262.0, 296.0, 0.36, 1, GOLD, 2.0)
        g.set('AchY', 290.0)
        def ach_(i):
            ls_ = g.pure(KStr + ':ParseIntoArray', SourceString=aget(g, 'CarAch', i), Delimiter='|', CullEmptyStrings=True)
            g.FOREACH(ls_, lambda el, j: (tx(g, el, 537.0, g.get('AchY'), 296.0, 0.38, 0, WHITE, 2.0), g.set('AchY', g.expr('AchY + 15.0'))))
            g.set('AchY', g.expr('AchY + 9.0'))
        g.FOR(0, g.expr('CarLvl - 1'), ach_)
    g.IF(g.expr('Screen == 2'), career)
    def carmis():   # C1 + R31 career (ui/mcarmission.scr): static non-bouncing single-line title + Career Difficulty selector!
        im(g, aget(g, 'CarIcon', g.get('CarPick')), 220.0, 413.0, 428.0, 578.0)
        g.IF(g.expr('CarPick < CarLvl'), lambda: im(g, g.get('StampTex'), 220.0, 413.0, 428.0, 578.0))
        # R32+R33: Frosted ocean-glass nameplate centered cleanly between < (162..226) and > (422..486) arrows!
        im(g, g.get('R32PlateTex'), 224.0, 592.0, 424.0, 646.0, c=(1.0, 1.0, 1.0, 0.95))
        tx(g, aget(g, 'CarTitle', g.get('CarPick')), 230.0, 599.0, 188.0, 0.31, 1, GOLD, 1.0)
        tx(g, cat(g, 'MISSION ', i2s(g, g.expr('CarPick + 1')), ' / 8'), 230.0, 620.0, 188.0, 0.30, 0, PALE, 1.4)
        def sec31_():   # AJ31M: secret status of a completed mission that has a secret (CarBon bit, credited on success)
            g.IF(g.expr('x != 0', x=g.pure(KM + ':And_IntInt', A=g.get('CarBon'), B=aget(g, 'CarBonM', g.get('CarPick')))),
                 lambda: tx(g, 'SECRET FOUND', 230.0, 649.0, 188.0, 0.30, 1, GOLD, 1.2), lambda: tx(g, 'SECRET NOT FOUND', 230.0, 649.0, 188.0, 0.30, 0, PALE, 1.2))
        g.IF(g.expr('(CarPick < CarLvl) && (m != 0)', m=aget(g, 'CarBonM', g.get('CarPick'))), sec31_)
        ls_ = g.pure(KStr + ':ParseIntoArray', SourceString=aget(g, 'CarDesc', g.get('CarPick')), Delimiter='|', CullEmptyStrings=False)
        nl_ = g.pure(KA + ':Array_Length', TargetArray=ls_)
        g.FOREACH(ls_, lambda el, i: tx(g, el, 556.0, g.expr('530.0 - n*8.0 + i*16.0', n=nl_, i=i), 288.0, 0.42, 0, WHITE, 2.0))
        # R32: Native frosted ocean-glass Career Difficulty selector pill (EASY / MEDIUM / HARD) centered below MISSION compass (y=258..304)!
        cd_cur_ = g.pure(KM + ':Round', A=g.oget(g.get('GM'), 'Difficulty', GCP))
        im(g, g.get('R32PlateTex'), 272.0, 258.0, 752.0, 304.0, c=(1.0, 1.0, 1.0, 0.96))
        tx(g, 'DIFFICULTY:', 286.0, 273.0, 126.0, 0.32, 1, PALE, 1.2)
        for dk_, dlbl_ in ((0, 'EASY'), (1, 'MEDIUM'), (2, 'HARD')):
            dx_ = 418.0 + dk_ * 106.0
            d_in_ = g.expr('(MX >= %.1f) && (MX <= %.1f) && (MY >= 265.0) && (MY <= 297.0)' % (dx_, dx_ + 98.0))
            d_on_ = g.expr('c == %d' % dk_, c=cd_cur_)
            g.IF(d_on_,
                 lambda dx_=dx_: im(g, g.get('R32BtnGoldTex'), dx_, 266.0, dx_ + 98.0, 296.0, c=(1.0, 1.0, 1.0, 1.0)),
                 lambda dx_=dx_, d_in_=d_in_: im(g, g.get('R32PillTex'), dx_, 266.0, dx_ + 98.0, 296.0, c=(1.0, g.pure(KM + ':SelectFloat', A=0.92, B=1.0, bPickA=d_in_), g.pure(KM + ':SelectFloat', A=0.56, B=1.0, bPickA=d_in_), g.pure(KM + ':SelectFloat', A=1.0, B=0.88, bPickA=d_in_))))
            tx(g, dlbl_, dx_ + 4.0, 273.0, 90.0, 0.31, 1, (1.0, g.pure(KM + ':SelectFloat', A=0.90, B=1.0, bPickA=d_on_), g.pure(KM + ':SelectFloat', A=0.28, B=1.0, bPickA=d_on_), 1.0), 1.0)
            g.IF(g.expr('Click && a', a=d_in_), lambda dk_=dk_: (g.oset(g.get('GM'), 'Difficulty', float(dk_), GCP), g.set('DiffSav31', dk_ + 1), g.call(HCP + ':WriteSave'), g.play(SND('int_click'), 0.25)))
        g.IF(g.get('GPMode27'), lambda: tx(g, 'X: DIFFICULTY   LB/RB: MISSION   B: BACK', 276.0, 678.0, 472.0, 0.30, 1, (0.86, 0.94, 1.0, 0.92), 1.2))
    g.IF(g.expr('Screen == 3'), carmis)
    g.IF(g.expr('Screen == 13'), records)
    # equipment (ui/mequip.scr): 4 category boxes with the chosen item, 3x3 item grid of the active tab, description panel + R31 full Xbox grid/tool highlight & equip!
    def eq_ybox31(x, y, w, h):
        gl_ = g.pure(KM + ':MakeColor', R=0.98, G=0.84, B=0.22, A=0.95)
        g.call(HUDP + ':DrawRect', RectColor=g.pure(KM + ':MakeColor', R=0.22, G=0.78, B=0.96, A=0.14), ScreenX=g.expr('OX + x*SX', x=x), ScreenY=g.expr('OY + y*SY', y=y), ScreenW=g.expr('w*SX', w=w), ScreenH=g.expr('h*SY', h=h))
        g.call(HUDP + ':DrawRect', RectColor=gl_, ScreenX=g.expr('OX + (x - 2.0)*SX', x=x), ScreenY=g.expr('OY + (y - 2.0)*SY', y=y), ScreenW=g.expr('(w + 4.0)*SX', w=w), ScreenH=g.expr('2.5*SY'))
        g.call(HUDP + ':DrawRect', RectColor=gl_, ScreenX=g.expr('OX + (x - 2.0)*SX', x=x), ScreenY=g.expr('OY + (y + h - 0.5)*SY', y=y, h=h), ScreenW=g.expr('(w + 4.0)*SX', w=w), ScreenH=g.expr('2.5*SY'))
        g.call(HUDP + ':DrawRect', RectColor=gl_, ScreenX=g.expr('OX + (x - 2.0)*SX', x=x), ScreenY=g.expr('OY + (y - 2.0)*SY', y=y), ScreenW=g.expr('2.5*SX'), ScreenH=g.expr('(h + 4.0)*SY', h=h))
        g.call(HUDP + ':DrawRect', RectColor=gl_, ScreenX=g.expr('OX + (x + w - 0.5)*SX', x=x, w=w), ScreenY=g.expr('OY + (y - 2.0)*SY', y=y), ScreenW=g.expr('2.5*SX'), ScreenH=g.expr('(h + 4.0)*SY', h=h))
    def equip():
        g.set('EqHover', -1)
        def catbox(c):
            idx = aget(g, 'EqSel', c)
            bx_c_ = g.expr('92.0 + 214.33*c', c=c)
            g.IF(g.expr('GPMode27 && (EqZone31 == 0) && (EqTab == c)', c=c), lambda: eq_ybox31(g.expr('b + 4.0', b=bx_c_), 168.0, 190.0, 162.0))
            im(g, aget(g, 'EqIcon', idx), g.expr('145.0 + 214.33*c', c=c), 198.0, g.expr('236.0 + 214.33*c', c=c), 286.0)   # UILAYOUT C2: icon 145..236 x 198..286 (was 139..242 x 198..299)
            nl_ = g.pure(KStr + ':ParseIntoArray', SourceString=aget(g, 'EqNameW', idx), Delimiter='|', CullEmptyStrings=True)   # UILAYOUT C2: bold .30 sp1 W161 at x+6, 1-2 lines
            nn_ = g.pure(KA + ':Array_Length', TargetArray=nl_)
            g.FOREACH(nl_, lambda el, i: tx(g, el, g.expr('114.0 + 214.33*c', c=c), g.expr('297.0 - (n - 1)*8.0 + i*16.0', n=nn_, i=i), 161.0, 0.3, 1, (1.0, 1.0, 1.0, 1.0), 1.0))
        g.FOR(0, 3, catbox)
        def slot(k):
            g.set('EqI', aget(g, 'EqSlot', g.expr('EqTab*18 + EqPage*9 + k', k=k)))   # fix36 mods
            x = g.expr('150.0 + 168.0*c', c=g.pure(KM + ':Percent_IntInt', A=k, B=3)); y = g.expr('359.0 + 110.0*r', r=g.pure(KM + ':Divide_IntInt', A=k, B=3))
            def item():
                ins = g.expr('(MX >= x - 20.0) && (MX <= x + 116.0) && (MY >= y - 4.0) && (MY <= y + 99.0)', x=x, y=y)
                gpf = g.expr('GPMode27 && (EqZone31 == 1) && (EqCell31 == k)', k=k)
                g.IF(g.expr('EqI == s', s=aget(g, 'EqSel', g.get('EqTab'))), lambda: im(g, g.get('SelTex'), g.expr('a - 20.0', a=x), g.expr('a - 4.0', a=y), g.expr('a + 116.0', a=x), g.expr('a + 99.0', a=y)))
                def hov():
                    g.set('EqHover', g.get('EqI'))
                    im(g, g.get('SelTex'), g.expr('a - 20.0', a=x), g.expr('a - 4.0', a=y), g.expr('a + 116.0', a=x), g.expr('a + 99.0', a=y), c=(1.0, 1.0, 1.0, 0.45))
                    g.IF(gpf, lambda: eq_ybox31(g.expr('a - 20.0', a=x), g.expr('a - 4.0', a=y), 136.0, 103.0))
                    def pick():
                        g.call(KA + ':Array_Set', TargetArray=g.get('EqSel'), Index=g.get('EqTab'), Item=g.get('EqI'), bSizeToFit=False)
                        g.play(SND('int_click'))
                    act_ = g.expr('(a && Click) || (b && GPAFire28)', a=ins, b=gpf)
                    g.IF(g.expr('c && ok', c=act_, ok=eqok(g.get('EqI'))), pick)   # C1 career: locked items cannot be picked
                g.IF(g.expr('a || b', a=ins, b=gpf), hov)
                im(g, aget(g, 'EqIcon', g.get('EqI')), x, y, g.expr('a + 96.0', a=x), g.expr('a + 96.0', a=y), c=(1.0, 1.0, 1.0, g.pure(KM + ':SelectFloat', A=1.0, B=0.22, bPickA=eqok(g.get('EqI')))))   # C1 career: locked = dimmed
            g.IF(g.expr('EqI >= 0'), item)
        g.FOR(0, 8, slot)
        g.IF(g.expr('p > 1', p=aget(g, 'EqPages', g.get('EqTab'))), lambda: tx(g, cat(g, 'PAGE ', i2s(g, g.expr('EqPage + 1')), '/', i2s(g, aget(g, 'EqPages', g.get('EqTab'))), ' - CLICK TAB AGAIN'), 108.0, 672.0, 520.0, 0.36, 1, (1.0, 0.85, 0.2, 1.0), 2.0))   # fix36 mods
        g.IF(g.get('GPMode27'), lambda: tx(g, 'LB/RB: CATEGORY   A: EQUIP   X: DIVE   B: BACK', 160.0, 690.0, 704.0, 0.30, 1, (0.86, 0.94, 1.0, 0.92), 1.2))
        d = g.pure(KM + ':SelectInt', A=g.get('EqHover'), B=aget(g, 'EqSel', g.get('EqTab')), bPickA=g.expr('EqHover >= 0'))
        tx(g, aget(g, 'EqName', d), 664.0, 404.0, 204.0, 0.3, 1, (1.0, 0.85, 0.2, 1.0), 1.0)   # UILAYOUT C2: name role bold .30 sp1 W204
        lines = g.pure(KStr + ':ParseIntoArray', SourceString=aget(g, 'EqDesc', d), Delimiter='|', CullEmptyStrings=False)
        g.FOREACH(lines, lambda el, i: tx(g, el, 658.0, g.expr('432.0 + i*17.0', i=i), 216.0, 0.5, 0, (1.0, 1.0, 1.0, 1.0), 2.0))
        g.IF(g.expr('!ok', ok=eqok(d)), lambda: (tx(g, 'LOCKED - EARN IT', 664.0, 638.0, 204.0, 0.3, 1, (1.0, 0.45, 0.3, 1.0), 1.0), tx(g, 'IN THE CAREER', 664.0, 654.0, 204.0, 0.3, 1, (1.0, 0.45, 0.3, 1.0), 1.0)))   # UILAYOUT C2: 2 lines .30   # C1 career
    def equip_enh19():
        g.set('EqHover', -1); g.set('EnhHover', -1)
        g.set('EqPage', g.pure(KM + ':SelectInt', A=g.get('EqPage'), B=0, bPickA=g.expr('EqPage < p', p=aget(g, 'EqPages', g.get('EqTab')))))   # PM28 loadout: page kept, clamped
        def catbox(c):
            bx = g.expr('92.0 + 214.33*c', c=c)
            g.IF(g.expr('EqTab == c', c=c), lambda: im(g, g.get('EnhCellSel'), g.expr('b + 6.0', b=bx), 194.0, g.expr('b + 192.0', b=bx), 326.0, c=(1.0, 0.88, 0.12, 0.55)))
            g.IF(g.expr('GPMode27 && (EqZone31 == 0) && (EqTab == c)', c=c), lambda: eq_ybox31(g.expr('b + 6.0', b=bx), 194.0, 186.0, 132.0))
            def hovc():
                im(g, g.get('EnhCellSel'), g.expr('b + 6.0', b=bx), 194.0, g.expr('b + 192.0', b=bx), 326.0, c=(1.0, 1.0, 1.0, 0.3))
                g.IF(g.expr('Click && (EqTab != c)', c=c), lambda: (g.set('EqTab', c), g.set('EqPage', 0), g.set('EnhLast', False), g.play(SND('int_click'))))
            g.IF(g.expr('(MX >= b) && (MX <= b + 198.0) && (MY >= 194.0) && (MY <= 332.0)', b=bx), hovc)
            idx = aget(g, 'EqSel', c)
            im(g, aget(g, 'EqIcon', idx), g.expr('145.0 + 214.33*c', c=c), 198.0, g.expr('236.0 + 214.33*c', c=c), 286.0)   # UILAYOUT C2: icon 145..236 x 198..286 (was 139..242 x 198..299)
            nl_ = g.pure(KStr + ':ParseIntoArray', SourceString=aget(g, 'EqNameW', idx), Delimiter='|', CullEmptyStrings=True)   # UILAYOUT C2: bold .30 sp1 W161 at x+6, 1-2 lines
            nn_ = g.pure(KA + ':Array_Length', TargetArray=nl_)
            g.FOREACH(nl_, lambda el, i: tx(g, el, g.expr('114.0 + 214.33*c', c=c), g.expr('297.0 - (n - 1)*8.0 + i*16.0', n=nn_, i=i), 161.0, 0.3, 1, (1.0, 1.0, 1.0, 1.0), 1.0))
        g.FOR(0, 3, catbox)
        g.set('EnhCols', 3)   # PM28 loadout (author): always the original 3x3 (was 4x3 with 10+ items, which moved every weapon out of its row)
        def slot(k):
            g.set('EqI', aget(g, 'EqSlot', g.expr('EqTab*18 + EqPage*9 + k', k=k)))   # PM28 loadout: 9 per page
            x = g.expr('168.0 + 128.0*c', c=g.pure(KM + ':Percent_IntInt', A=k, B=3))
            y = g.expr('350.0 + 82.0*r', r=g.pure(KM + ':Divide_IntInt', A=k, B=g.get('EnhCols')))
            def item():
                x2 = g.expr('a + 120.0', a=x); y2 = g.expr('a + 72.0', a=y)
                ins = g.expr('(MX >= x) && (MX <= x + 120.0) && (MY >= y) && (MY <= y + 72.0)', x=x, y=y)
                gpf = g.expr('GPMode27 && (EqZone31 == 1) && (EqCell31 == k)', k=k)
                im(g, g.get('EnhCellTex'), x, y, x2, y2)
                g.IF(g.expr('EqI == s', s=aget(g, 'EqSel', g.get('EqTab'))), lambda: im(g, g.get('EnhCellSel'), x, y, x2, y2))
                def hov():
                    g.set('EqHover', g.get('EqI'))
                    im(g, g.get('EnhCellSel'), x, y, x2, y2, c=(1.0, 1.0, 1.0, 0.45))
                    g.IF(gpf, lambda: eq_ybox31(x, y, 120.0, 72.0))
                    def pick():
                        g.call(KA + ':Array_Set', TargetArray=g.get('EqSel'), Index=g.get('EqTab'), Item=g.get('EqI'), bSizeToFit=False)
                        g.set('EnhLast', False); g.play(SND('int_click'))
                    act_ = g.expr('(a && Click) || (b && GPAFire28)', a=ins, b=gpf)
                    g.IF(g.expr('c && ok', c=act_, ok=eqok(g.get('EqI'))), pick)
                g.IF(g.expr('a || b', a=ins, b=gpf), hov)
                im(g, aget(g, 'EqIcon', g.get('EqI')), g.expr('a + 25.0', a=x), g.expr('a + 1.0', a=y), g.expr('a + 95.0', a=x), g.expr('a + 71.0', a=y), c=(1.0, 1.0, 1.0, g.pure(KM + ':SelectFloat', A=1.0, B=0.22, bPickA=eqok(g.get('EqI')))))
            g.IF(g.expr('EqI >= 0'), item)
        g.FOR(0, 8, slot)
        def more28():   # PM28 loadout: page button right of the grid (only when the category has > 9 items)
            def cell31(tex, c=(1.0, 1.0, 1.0, 1.0)):   # UI31: 3-slice cell (30 px ends keep the 120x72 bevel; was the whole cell squeezed into 88 px)
                im(g, tex, 550.0, 432.0, 580.0, 504.0, 0.0, 0.0, 0.25, 1.0, c=c)
                im(g, tex, 580.0, 432.0, 602.0, 504.0, 0.25, 0.0, 0.5, 1.0, c=c)
                im(g, tex, 602.0, 432.0, 632.0, 504.0, 0.75, 0.0, 0.25, 1.0, c=c)
            cell31(g.get('EnhCellTex'))   # UI31: box x 550-632 = centred in the grid (544) .. info panel (~637) gap (was 560-648, into the panel)
            in_m_ = g.expr('(MX >= 550.0) && (MX <= 632.0) && (MY >= 432.0) && (MY <= 504.0)')
            gpf_m_ = g.expr('GPMode27 && (EqZone31 == 1) && (EqCell31 == 9)')
            def hovm():
                cell31(g.get('EnhCellSel'), (1.0, 1.0, 1.0, 0.45))
                g.IF(gpf_m_, lambda: eq_ybox31(550.0, 432.0, 82.0, 72.0))
                g.IF(g.expr('(a && Click) || (b && GPAFire28)', a=in_m_, b=gpf_m_), lambda: (g.set('EqPage', g.pure(KM + ':Percent_IntInt', A=g.expr('EqPage + 1'), B=g.pure(KM + ':Max', A=1, B=aget(g, 'EqPages', g.get('EqTab'))))), g.set('EqCell31', 0), g.play(SND('int_click'))))
            g.IF(g.expr('a || b', a=in_m_, b=gpf_m_), hovm)
            tx(g, 'MORE', 550.0, 444.0, 82.0, 0.36, 1, (1.0, 0.88, 0.12, 1.0), 2.0)
            tx(g, cat(g, 'PAGE ', i2s(g, g.expr('EqPage + 1')), '/', i2s(g, aget(g, 'EqPages', g.get('EqTab')))), 550.0, 474.0, 82.0, 0.5, 0, (1.0, 1.0, 1.0, 1.0), 1.0)   # UI31: font 0 (arial_bold has no digits or '/')
        g.IF(g.expr('p > 1', p=aget(g, 'EqPages', g.get('EqTab'))), more28)
        def tools_():
            im(g, g.get('EnhFrameTex'), 162.0, 596.0, 553.0, 683.0)
            def tool(k):
                x = g.expr('168.0 + 128.0*k', k=k); x2 = g.expr('a + 120.0', a=x)
                in_t_ = g.expr('(MX >= x) && (MX <= x + 120.0) && (MY >= 602.0) && (MY <= 674.0)', x=x)
                gpf_t_ = g.expr('GPMode27 && (EqZone31 == 2) && (EqToolFoc31 == k)', k=k)
                im(g, g.get('EnhCellTex'), x, 602.0, x2, 674.0)
                g.IF(g.expr('EnhTool == k', k=k), lambda: im(g, g.get('EnhCellSel'), x, 602.0, x2, 674.0))
                def hov():
                    g.set('EnhHover', k)
                    im(g, g.get('EnhCellSel'), x, 602.0, x2, 674.0, c=(1.0, 1.0, 1.0, 0.45))
                    g.IF(gpf_t_, lambda: eq_ybox31(x, 602.0, 120.0, 72.0))
                    g.IF(g.expr('(a && Click) || (b && GPAFire28)', a=in_t_, b=gpf_t_), lambda: (g.set('EnhTool', k), g.set('EnhLast', True), g.call(HCP + ':WriteSave'), g.play(SND('int_click'))))
                g.IF(g.expr('a || b', a=in_t_, b=gpf_t_), hov)
                im(g, aget(g, 'EnhIcon', k), g.expr('a + 33.0', a=x), 603.0, g.expr('a + 87.0', a=x), 657.0)
                tx(g, aget(g, 'EnhName', k), x, 658.0, 120.0, 0.28, 1, (1.0, 1.0, 1.0, 1.0), 2.0)
            g.FOR(0, 2, tool)
            im(g, g.get('EnhCapTex'), 174.0, 588.0, 239.0, 604.0)
        g.IF(g.expr('EqTab == 0'), tools_)
        g.IF(g.get('GPMode27'), lambda: tx(g, 'LB/RB: CATEGORY   A: EQUIP   X: DIVE   B: BACK', 160.0, 690.0, 704.0, 0.30, 1, (0.86, 0.94, 1.0, 0.92), 1.2))
        def tpanel():
            ti = g.pure(KM + ':SelectInt', A=g.get('EnhHover'), B=g.get('EnhTool'), bPickA=g.expr('EnhHover >= 0'))
            tx(g, aget(g, 'EnhName', ti), 664.0, 404.0, 204.0, 0.3, 1, (1.0, 0.85, 0.2, 1.0), 1.0)   # UILAYOUT C2
            tl_ = g.pure(KStr + ':ParseIntoArray', SourceString=aget(g, 'EnhDesc', ti), Delimiter='|', CullEmptyStrings=False)
            g.FOREACH(tl_, lambda el, i: tx(g, el, 658.0, g.expr('432.0 + i*17.0', i=i), 216.0, 0.5, 0, (1.0, 1.0, 1.0, 1.0), 2.0))
            tx(g, g.pure(KM + ':SelectString', A='TOOL - PRESS X', B='TOOL - PRESS B', bPickA=g.get('GPMode27')), 664.0, 638.0, 204.0, 0.3, 1, (1.0, 0.88, 0.12, 1.0), 1.0); tx(g, 'ON THE DIVE', 664.0, 654.0, 204.0, 0.3, 1, (1.0, 0.88, 0.12, 1.0), 1.0)   # UILAYOUT C2 + R34 controller hint
        def wpanel():
            d = g.pure(KM + ':SelectInt', A=g.get('EqHover'), B=aget(g, 'EqSel', g.get('EqTab')), bPickA=g.expr('EqHover >= 0'))
            tx(g, aget(g, 'EqName', d), 664.0, 404.0, 204.0, 0.3, 1, (1.0, 0.85, 0.2, 1.0), 1.0)   # UILAYOUT C2: name role bold .30 sp1 W204
            lines = g.pure(KStr + ':ParseIntoArray', SourceString=aget(g, 'EqDesc', d), Delimiter='|', CullEmptyStrings=False)
            g.FOREACH(lines, lambda el, i: tx(g, el, 658.0, g.expr('432.0 + i*17.0', i=i), 216.0, 0.5, 0, (1.0, 1.0, 1.0, 1.0), 2.0))
            g.IF(g.expr('!ok', ok=eqok(d)), lambda: (tx(g, 'LOCKED - EARN IT', 664.0, 638.0, 204.0, 0.3, 1, (1.0, 0.45, 0.3, 1.0), 1.0), tx(g, 'IN THE CAREER', 664.0, 654.0, 204.0, 0.3, 1, (1.0, 0.45, 0.3, 1.0), 1.0)))   # UILAYOUT C2: 2 lines .30
        g.IF(g.expr('(EqTab == 0) && ((EnhHover >= 0) || ((EqHover < 0) && EnhLast))'), tpanel, wpanel)
    g.IF(g.expr('Screen == 8'), lambda: g.IF(g.expr('GameMode == 1'), equip_enh19, equip))   # ENH19b: every Enhanced category page (Original: equip() unchanged)
    def draw_mrandom31():
        # R31: UV-crop ov_mrandom_%d into top (y=0..582) + bottom-right (x=490..1024, y=582..768) so the old baked-in level name text at x=0..490, y=582..656 NEVER draws behind our crisp static nameplate!
        ov_t_ = T_(g, g.expr('40 + MapIdx'))
        tc_w_ = g.pure(KM + ':MakeColor', R=1.0, G=1.0, B=1.0, A=1.0)
        g.call(HUDP + ':DrawTexture', Texture=ov_t_, ScreenX=g.get('OX'), ScreenY=g.get('OY'), ScreenW=g.expr('1024.0*SX'), ScreenH=g.expr('582.0*SY'), TextureU=0.0, TextureV=0.0, TextureUWidth=1.0, TextureVHeight=582.0 / 768.0, TintColor=tc_w_, BlendMode='BLEND_Translucent', Scale=1.0)
        g.call(HUDP + ':DrawTexture', Texture=ov_t_, ScreenX=g.expr('OX + 490.0*SX'), ScreenY=g.expr('OY + 582.0*SY'), ScreenW=g.expr('534.0*SX'), ScreenH=g.expr('186.0*SY'), TextureU=490.0 / 1024.0, TextureV=582.0 / 768.0, TextureUWidth=534.0 / 1024.0, TextureVHeight=186.0 / 768.0, TintColor=tc_w_, BlendMode='BLEND_Translucent', Scale=1.0)
        # R32: Native frosted ocean-glass level nameplate seamless between < (163..227) and > (421..485) arrows across ALL 16 levels!
        im(g, g.get('R32PlateTex'), 224.0, 592.0, 424.0, 646.0, c=(1.0, 1.0, 1.0, 0.96))
        tx(g, aget(g, 'MapTitle', g.get('MapIdx')), 231.0, 602.0, 186.0, 0.31, 1, GOLD, 1.0)
        tx(g, cat(g, 'LEVEL ', i2s(g, g.expr('MapIdx + 1')), ' / ', i2s(g, g.pure(KA + ':Array_Length', TargetArray=g.get('MapLevels')))), 231.0, 624.0, 186.0, 0.29, 0, PALE, 1.4)
        # R32+R33: Native frosted ocean-glass CUSTOMIZE SHARKS button directly on Random Mission level select (shifted 4px up for clean gap above bottom bar!)
        def draw_shk_btn31():
            in_cs_ = g.expr('(MX >= 358.0) && (MX <= 666.0) && (MY >= 656.0) && (MY <= 696.0)')
            is_cust_ = g.expr('(SharkDeny != 0) || (SharkMin != 2) || (SharkMax != 4) || (ShkCfgSum31 > 0)')
            g.IF(g.expr('a || b', a=in_cs_, b=is_cust_),
                 lambda: im(g, g.get('R32BtnGoldTex'), 358.0, 656.0, 666.0, 696.0, c=(1.0, 1.0, 1.0, 1.0)),
                 lambda: im(g, g.get('R32BtnTex'), 358.0, 656.0, 666.0, 696.0, c=(1.0, 1.0, 1.0, 0.96)))
            tx(g, g.pure(KM + ':SelectString', A='CUSTOMIZE SHARKS  (CUSTOM)', B='CUSTOMIZE SHARKS', bPickA=is_cust_), 368.0, 669.0, 288.0, 0.34, 1, (1.0, g.pure(KM + ':SelectFloat', A=0.90, B=1.0, bPickA=g.expr('a || b', a=in_cs_, b=is_cust_)), g.pure(KM + ':SelectFloat', A=0.28, B=1.0, bPickA=g.expr('a || b', a=in_cs_, b=is_cust_)), 1.0), 1.2)
            g.IF(g.expr('Click && a', a=in_cs_), lambda: (g.set('ShkCfgOpen31', True), g.set('ShkCfgRow31', 0), g.set('Click', False), g.play(SND('int_click'), 0.25)))
        g.IF(g.expr('!ShkCfgOpen31'), draw_shk_btn31)
    g.IF(g.expr('Screen == 1'), draw_mrandom31)
    g.IF(g.expr('Screen == 5'), lambda: im(g, T_(g, g.expr('31 + HelpTopic')), 0.0, 0.0, 1024.0, 768.0))
    g.IF(g.expr('(Screen != 4) && !(v && d)', v=g.pure(KS + ':IsValid', Object=g.get('GM')), d=g.oget(g.get('GM'), 'DevOn', GCP)), lambda: g.set('SetDragI', -1))
    # Clean in-game Pause (Esc) screen only — Display & Underwater sliders moved into F8 Developer Settings!
    g.IF(g.expr('Screen == 10'), lambda: im(g, T_(g, 38), 0.0, 0.0, 1024.0, 768.0))
    def debrief():
        def ln(el, i):
            # gdebrief: title arial 0.8, kill lines arial 0.6 (shark_game.dll format strings), centred in the 277..747 text frame
            # SUCC19: career success = original stack (ref 04): no title, lines from y 244 at a 23 px pitch, bonus block 180 px lower (room for its icon)
            ycs_ = g.expr('244.0 + i*23.0 + 180.0*bb', i=i, bb=b2f(g, g.expr('(DebriefBonIdx >= 0) && (i >= DebriefBonIdx)', i=i)))
            yct_ = g.expr('330.0 - n*12.0 + i*24.0', n=g.pure(KA + ':Array_Length', TargetArray=g.get('DebriefLines')), i=i)
            tx(g, el, 277.0, g.pure(KM + ':SelectFloat', A=ycs_, B=yct_, bPickA=g.get('DebriefCS')), 470.0,
               g.pure(KM + ':SelectFloat', A=0.65, B=g.pure(KM + ':SelectFloat', A=0.8, B=0.55, bPickA=g.expr('i == 0', i=i)), bPickA=g.get('DebriefCS')), 0, (1.0, 1.0, 1.0, 1.0), 2.0)
        g.FOREACH(g.get('DebriefLines'), ln)
    g.IF(g.expr('Screen == 12'), debrief)
    def dico_():   # C1 career: reward / secret item icons (original brf_succ / bon_desc equip_icon images) above the debrief text
        cx2_ = g.oget(g.get('GM'), 'CareerIdx', GCP); ok2_ = g.oget(g.get('GM'), 'Success', GCP)
        g.IF(g.expr('(c >= 0) && s && v', c=cx2_, s=ok2_, v=g.pure(KS + ':IsValid', Object=aget(g, 'CarRwd', cx2_))), lambda: im(g, aget(g, 'CarRwd', cx2_), 448.0, 100.0, 576.0, 228.0))   # SUCC19: centred above the text (ref 04 art y 102-225)
        g.IF(g.expr('(c >= 0) && s && b && v && (DebriefBonIdx >= 0)', c=cx2_, s=ok2_, b=g.oget(g.get('GM'), 'BonusFound', GCP), v=g.pure(KS + ':IsValid', Object=aget(g, 'CarBIc', cx2_))),
             lambda: im(g, aget(g, 'CarBIc', cx2_), 448.0, g.expr('275.0 + DebriefBonIdx*23.0'), 576.0, g.expr('403.0 + DebriefBonIdx*23.0')))   # SUCC19: bonus icon between the two text blocks (ref 04 art y 394-512)
    g.IF(g.expr('(Screen == 12) && v', v=g.pure(KS + ':IsValid', Object=g.get('GM'))), dico_)
    def paedia():
        tx(g, aget(g, 'PaName', g.get('PaIdx')), 0.0, 68.0, 1024.0, 0.6, 2, (1.0, 0.85, 0.2, 1.0), 1.0)
        tx(g, aget(g, 'PaLat', g.get('PaIdx')), 0.0, 112.0, 1024.0, 0.6, 0, (0.85, 0.9, 1.0, 1.0), 2.0)
        ag = aget(g, 'PaAggr', g.get('PaIdx'))
        tx(g, cat(g, 'AGGRESSIVITY ', i2s(g, ag), '/3'), 680.0, 80.0, 280.0, 0.45, 0, (1.0, g.expr('1.0 - a*0.25', a=ag), g.expr('1.0 - a*0.3', a=ag), 1.0), 2.0)
        lines = g.pure(KStr + ':ParseIntoArray', SourceString=aget(g, 'PaDesc', g.get('PaIdx')), Delimiter='|', CullEmptyStrings=False)
        nl = g.pure(KA + ':Array_Length', TargetArray=lines)
        g.FOREACH(lines, lambda el, i: tx(g, el, 134.0, g.expr('611.0 - n*8.5 + i*17.0', n=nl, i=i), 756.0, 0.5, 0, (1.0, 1.0, 1.0, 1.0), 2.0))
    g.IF(g.expr('Screen == 7'), paedia)
    g.set('PendingBtn', -1)
    nb = g.pure(KA + ':Array_Length', TargetArray=g.get('BtnScreen'))
    def btn(i):
        a1 = g.brk(aget(g, 'BtnArea', i)); a2 = g.brk(aget(g, 'BtnArea2', i))
        b1 = g.brk(aget(g, 'BtnBox', i)); b2 = g.brk(aget(g, 'BtnBox2', i))
        bid = aget(g, 'BtnId', i)
        def visible():
            inside = g.expr('(MX >= ax) && (MX <= bx) && (MY >= ay) && (MY <= by)', ax=a1['X'], ay=a1['Y'], bx=a2['X'], by=a2['Y'])
            diff = g.pure(KM + ':Round', A=g.oget(g.get('GM'), 'Difficulty', GCP))
            sel_a = g.expr('ins || ((Screen == 1) && (d + 5 == id)) || ((Screen == 8) && (EqTab + 12 == id))', ins=inside, d=diff, id=bid)
            sel_b = g.expr('((Screen == 2) && (id == 7)) || ((Screen == 4) && (SetTab + 10 == id)) || ((Screen == 5) && (HelpTopic + 30 == id))', id=bid)
            sel = g.expr('a || b', a=sel_a, b=sel_b)   # C1 + R34: highlight active Settings tab & Help topic!
            # R30 Native Xbox UI: ZERO crosshair, ZERO bottom bar — direct native button glow highlight!
            g.IF(sel, lambda: im(g, aget(g, 'BtnTexS', i), b1['X'], b1['Y'], b2['X'], b2['Y']),
                      lambda: im(g, aget(g, 'BtnTexN', i), b1['X'], b1['Y'], b2['X'], b2['Y']))
            def gp_btn_hl30():
                bx1_ = a1['X']; by1_ = a1['Y']; bw_ = g.expr('x2 - x1', x1=a1['X'], x2=a2['X']); bh_ = g.expr('y2 - y1', y1=a1['Y'], y2=a2['Y'])
                gl_ = g.pure(KM + ':MakeColor', R=0.98, G=0.84, B=0.22, A=0.92)
                g.call(HUDP + ':DrawRect', RectColor=g.pure(KM + ':MakeColor', R=0.22, G=0.78, B=0.96, A=0.14), ScreenX=g.expr('OX + x*SX', x=bx1_), ScreenY=g.expr('OY + y*SY', y=by1_), ScreenW=g.expr('w*SX', w=bw_), ScreenH=g.expr('h*SY', h=bh_))
                g.call(HUDP + ':DrawRect', RectColor=gl_, ScreenX=g.expr('OX + (x - 2.0)*SX', x=bx1_), ScreenY=g.expr('OY + (y - 2.0)*SY', y=by1_), ScreenW=g.expr('(w + 4.0)*SX', w=bw_), ScreenH=g.expr('2.5*SY'))
                g.call(HUDP + ':DrawRect', RectColor=gl_, ScreenX=g.expr('OX + (x - 2.0)*SX', x=bx1_), ScreenY=g.expr('OY + (y + h - 0.5)*SY', y=by1_, h=bh_), ScreenW=g.expr('(w + 4.0)*SX', w=bw_), ScreenH=g.expr('2.5*SY'))
                g.call(HUDP + ':DrawRect', RectColor=gl_, ScreenX=g.expr('OX + (x - 2.0)*SX', x=bx1_), ScreenY=g.expr('OY + (y - 2.0)*SY', y=by1_), ScreenW=g.expr('2.5*SX'), ScreenH=g.expr('(h + 4.0)*SY', h=bh_))
                g.call(HUDP + ':DrawRect', RectColor=gl_, ScreenX=g.expr('OX + (x + w - 0.5)*SX', x=bx1_, w=bw_), ScreenY=g.expr('OY + (y - 2.0)*SY', y=by1_), ScreenW=g.expr('2.5*SX'), ScreenH=g.expr('(h + 4.0)*SY', h=bh_))
            g.IF(g.expr('ins && GPMode27 && (Screen != 4) && (Screen != 6)', ins=inside), gp_btn_hl30)
            g.IF(g.expr('ins && Click && (PendingBtn < 0) && !mo', ins=inside, mo=g.expr('(Screen == 1) && ShkCfgOpen31')), lambda: g.set('PendingBtn', bid))
        okv = g.oget(g.get('GM'), 'Success', GCP)
        hd_12a = g.expr('(id == 2) || ((id == 3) && ok) || ((id == 10) && !DebriefCS)', id=bid, ok=okv)
        hd_12b = g.expr('((id == 9) && ok && !DebriefCS) || ((id == 11) && !(ok && !DebriefCS))', id=bid, ok=okv)
        hd_12 = g.expr('(Screen == 12) && (a || b)', a=hd_12a, b=hd_12b)
        hd_oth = g.expr('((Screen == 2) && (id == 3)) || ((Screen == 7) && (id == 8))', id=bid)
        hide = g.expr('a || b', a=hd_12, b=hd_oth)   # SUCC19 + C1 + R34: hide dead Sharkopedia DIVER stub (Screen 7 id 8) & inactive Debrief buttons
        g.IF(g.expr('(s == Screen) && !hd', s=aget(g, 'BtnScreen', i), hd=hide), visible)
    g.FOR(0, g.expr('n - 1', n=nb), btn)
    # R32: Native Frosted Ocean-Glass CUSTOMIZE SHARKS Modal (T_R32_GlassPanel + GlassPillSmall + GlassBtn/Gold), 1:1 with ui-artist spec (#394)!
    def draw_shkcfg_modal31():
        g.call(KA + ':Array_Resize', TargetArray=g.get('SharkQty31'), Size=9)
        g.set('ShkCfgSum31', 0)
        def sum_q31(qi):
            g.set('ShkCfgSum31', g.expr('ShkCfgSum31 + q', q=aget(g, 'SharkQty31', qi)))
        g.FOR(0, 8, sum_q31)
        def clamp_pins31():   # R34: Enforce total sum(SharkQty31) <= SharkMax in one O(9) pass!
            g.set('ShkCfgSum31', 0)
            def cp_i31(qi):
                qv_ = aget(g, 'SharkQty31', qi)
                rem_ = g.pure(KM + ':Max', A=0, B=g.expr('SharkMax - ShkCfgSum31'))
                nv_ = g.pure(KM + ':Min', A=qv_, B=rem_)
                g.call(KA + ':Array_Set', TargetArray=g.get('SharkQty31'), Index=qi, Item=nv_, bSizeToFit=False)
                g.set('ShkCfgSum31', g.expr('ShkCfgSum31 + q', q=nv_))
            g.FOR(0, 8, cp_i31)
        # Soft translucent ocean veil so the live ocean breathes cleanly behind the frosted glass panel (82..942 x 110..650 = 860x540)
        g.call(HUDP + ':DrawRect', RectColor=g.pure(KM + ':MakeColor', R=0.006, G=0.022, B=0.045, A=0.52), ScreenX=0.0, ScreenY=0.0, ScreenW=g.get('VW'), ScreenH=g.get('VH'))
        im(g, g.get('R32PanelTex'), 82.0, 110.0, 942.0, 650.0, c=(1.0, 1.0, 1.0, 0.98))
        tx(g, 'CUSTOMIZE SHARKS', 82.0, 136.0, 860.0, 0.52, 1, GOLD, 1.6)
        def sc_hl(rx, rw, ry, rh, foc):
            def do_h():
                g.call(HUDP + ':DrawRect', RectColor=g.pure(KM + ':MakeColor', R=0.22, G=0.68, B=0.88, A=0.20), ScreenX=g.expr('OX + %.1f*SX' % rx), ScreenY=g.expr('OY + %.1f*SY' % ry), ScreenW=g.expr('%.1f*SX' % rw), ScreenH=g.expr('%.1f*SY' % rh))
                g.call(HUDP + ':DrawRect', RectColor=g.pure(KM + ':MakeColor', R=0.98, G=0.86, B=0.28, A=0.95), ScreenX=g.expr('OX + %.1f*SX' % rx), ScreenY=g.expr('OY + %.1f*SY' % ry), ScreenW=g.expr('3.0*SX'), ScreenH=g.expr('%.1f*SY' % rh))
            g.IF(foc, do_h)
        def step_btn(bx, by, bw, bh, lbl, act_cond, on_act):
            in_b_ = g.expr('(MX >= %.1f) && (MX <= %.1f) && (MY >= %.1f) && (MY <= %.1f)' % (bx, bx + bw, by, by + bh))
            im(g, g.get('R32PillTex'), bx, by, bx + bw, by + bh, c=(1.0, g.pure(KM + ':SelectFloat', A=0.90, B=1.0, bPickA=in_b_), g.pure(KM + ':SelectFloat', A=0.46, B=1.0, bPickA=in_b_), 1.0))
            tx(g, lbl, bx, by + 5.0, bw, 0.36, 1, WHITE, 1.0)
            g.IF(g.expr('(a && Click) || b', a=in_b_, b=act_cond), lambda: (on_act(), g.call(HCP + ':WriteSave'), g.play(SND('int_click'), 0.22)))
        # Side-by-side MIN SHARKS (Row 0) & MAX SHARKS (Row 1) neatly nested in the upper frosted glass well (y=188..231)!
        r0_in_ = g.expr('(MX >= 122.0) && (MX <= 488.0) && (MY >= 188.0) && (MY <= 231.0)')
        r0_gp_ = g.expr('GPMode27 && (ShkCfgRow31 == 0)')
        sc_hl(122.0, 366.0, 190.0, 38.0, g.expr('a || b', a=r0_in_, b=r0_gp_))
        tx(g, 'MIN SHARKS', 140.0, 200.0, 156.0, 0.38, 1, PALE, 1.3)
        step_btn(304.0, 196.0, 38.0, 26.0, '-', g.expr('a && (GPAdj28 < 0)', a=r0_gp_), lambda: (g.set('SharkRandom', 1), g.set('SharkMin', g.pure(KM + ':Max', A=1, B=g.expr('SharkMin - 1')))))
        tx(g, i2s(g, g.get('SharkMin')), 344.0, 198.0, 60.0, 0.44, 1, GOLD, 1.2)
        step_btn(406.0, 196.0, 38.0, 26.0, '+', g.expr('a && (GPAFire28 || (GPAdj28 > 0))', a=r0_gp_), lambda: (g.set('SharkRandom', 1), g.set('SharkMin', g.pure(KM + ':Min', A=8, B=g.expr('SharkMin + 1'))), g.set('SharkMax', g.pure(KM + ':Max', A=g.get('SharkMax'), B=g.get('SharkMin')))))
        r1_in_ = g.expr('(MX >= 516.0) && (MX <= 882.0) && (MY >= 188.0) && (MY <= 231.0)')
        r1_gp_ = g.expr('GPMode27 && (ShkCfgRow31 == 1)')
        sc_hl(516.0, 366.0, 190.0, 38.0, g.expr('a || b', a=r1_in_, b=r1_gp_))
        tx(g, 'MAX SHARKS', 536.0, 200.0, 156.0, 0.38, 1, PALE, 1.3)
        step_btn(702.0, 196.0, 38.0, 26.0, '-', g.expr('a && (GPAdj28 < 0)', a=r1_gp_), lambda: (g.set('SharkRandom', 1), g.set('SharkMax', g.pure(KM + ':Max', A=1, B=g.expr('SharkMax - 1'))), g.set('SharkMin', g.pure(KM + ':Min', A=g.get('SharkMin'), B=g.get('SharkMax'))), clamp_pins31()))
        tx(g, i2s(g, g.get('SharkMax')), 742.0, 198.0, 60.0, 0.44, 1, GOLD, 1.2)
        step_btn(804.0, 196.0, 38.0, 26.0, '+', g.expr('a && (GPAFire28 || (GPAdj28 > 0))', a=r1_gp_), lambda: (g.set('SharkRandom', 1), g.set('SharkMax', g.pure(KM + ':Min', A=8, B=g.expr('SharkMax + 1')))))
        # Column headers
        tx(g, 'SPECIES', 142.0, 243.0, 280.0, 0.32, 1, PALE, 1.2)
        tx(g, 'STATUS', 478.0, 243.0, 104.0, 0.32, 1, PALE, 1.2)
        tx(g, 'QUANTITY', 654.0, 243.0, 196.0, 0.32, 1, PALE, 1.2)
        # Rows 2..10: All 9 Species (aligned 1:1 to T_R32_GlassPanel alternating glass bands!)
        for si31_, (sn31_, sl31_) in enumerate(SP30_UI):
            ry31_ = 263.3 + si31_ * 32.55
            is_meg31_ = ('mega' in sn31_.lower())
            rin_ = g.expr('(MX >= 122.0) && (MX <= 882.0) && (MY >= %.1f) && (MY <= %.1f)' % (ry31_, ry31_ + 32.0))
            rgp_ = g.expr('GPMode27 && (ShkCfgRow31 == %d)' % (2 + si31_))
            sc_hl(122.0, 760.0, ry31_ + 1.0, 30.0, g.expr('a || b', a=rin_, b=rgp_))
            dn31_ = g.expr('x != 0', x=g.pure(KM + ':And_IntInt', A=g.get('SharkDeny'), B=1 << si31_))
            qv31_ = aget(g, 'SharkQty31', si31_)
            tx(g, sl31_, 142.0, ry31_ + 7.0, 280.0, 0.38, 1,
               (g.pure(KM + ':SelectFloat', A=0.58, B=1.0, bPickA=dn31_),
                g.pure(KM + ':SelectFloat', A=0.72, B=1.0, bPickA=dn31_),
                g.pure(KM + ':SelectFloat', A=0.84, B=1.0, bPickA=dn31_),
                g.pure(KM + ':SelectFloat', A=0.78, B=1.0, bPickA=dn31_)), 1.3)
            # ON / OFF frosted pill (seafoam emerald ON / coral rose OFF)
            in_st_ = g.expr('(MX >= 482.0) && (MX <= 578.0) && (MY >= %.1f) && (MY <= %.1f)' % (ry31_ + 3.5, ry31_ + 28.5))
            im(g, g.get('R32PillTex'), 482.0, ry31_ + 3.5, 578.0, ry31_ + 28.5, c=(
                g.pure(KM + ':SelectFloat', A=1.0, B=0.52, bPickA=dn31_),
                g.pure(KM + ':SelectFloat', A=0.54, B=1.0, bPickA=dn31_),
                g.pure(KM + ':SelectFloat', A=0.52, B=0.78, bPickA=dn31_),
                g.pure(KM + ':SelectFloat', A=1.0, B=0.94, bPickA=in_st_)))
            tx(g, g.pure(KM + ':SelectString', A='OFF', B='ON', bPickA=dn31_), 486.0, ry31_ + 8.5, 88.0, 0.34, 1, WHITE, 1.0)
            def tog_sp31(si_=si31_, dn_=dn31_):
                g.set('SharkRandom', 1)
                g.set('SharkDeny', g.pure(KM + ':Xor_IntInt', A=g.get('SharkDeny'), B=1 << si_))
                g.IF(g.expr('!d', d=dn_), lambda: g.call(KA + ':Array_Set', TargetArray=g.get('SharkQty31'), Index=si_, Item=0, bSizeToFit=False))
                g.call(HCP + ':WriteSave'); g.play(SND('int_click'), 0.22)
            g.IF(g.expr('(a && Click) || (b && GPAFire28)', a=in_st_, b=rgp_), lambda si_=si31_, dn_=dn31_: tog_sp31(si_, dn_))
            def dec_q31(si_=si31_, qv_=qv31_):
                g.set('SharkRandom', 1)
                g.call(KA + ':Array_Set', TargetArray=g.get('SharkQty31'), Index=si_, Item=g.pure(KM + ':Max', A=0, B=g.expr('q - 1', q=qv_)), bSizeToFit=False)
            def inc_q31(si_=si31_, qv_=qv31_, meg_=is_meg31_):
                g.set('SharkRandom', 1)
                g.set('SharkDeny', g.pure(KM + ':And_IntInt', A=g.get('SharkDeny'), B=~(1 << si_)))
                cap_ = 1 if meg_ else g.get('SharkMax')
                can_inc_ = g.expr('(q < c) && (ShkCfgSum31 < SharkMax)', q=qv_, c=cap_)
                g.call(KA + ':Array_Set', TargetArray=g.get('SharkQty31'), Index=si_, Item=g.pure(KM + ':SelectInt', A=g.expr('q + 1', q=qv_), B=qv_, bPickA=can_inc_), bSizeToFit=False)
            step_btn(660.0, ry31_ + 3.5, 38.0, 25.0, '-', g.expr('a && (GPAdj28 < 0)', a=rgp_), lambda si_=si31_, qv_=qv31_: dec_q31(si_, qv_))
            q_pin_ = g.expr('q > 0', q=qv31_)
            q_lbl_ = g.pure(KM + ':SelectString', A=i2s(g, qv31_), B='AUTO', bPickA=q_pin_)
            tx(g, q_lbl_, 700.0, ry31_ + 7.0, 104.0, 0.38, 1,
               (g.pure(KM + ':SelectFloat', A=1.0, B=0.76, bPickA=q_pin_),
                g.pure(KM + ':SelectFloat', A=0.88, B=0.90, bPickA=q_pin_),
                g.pure(KM + ':SelectFloat', A=0.26, B=1.0, bPickA=q_pin_), 1.0), 1.0)
            step_btn(806.0, ry31_ + 3.5, 38.0, 25.0, '+', g.expr('a && (GPAdj28 > 0)', a=rgp_), lambda si_=si31_, qv_=qv31_, meg_=is_meg31_: inc_q31(si_, qv_, meg_))
        # Live summary + Native Frosted Glass Footer Buttons (RESET DEFAULT | DONE)
        tx(g, cat(g, 'PINNED: ', i2s(g, g.get('ShkCfgSum31')), ' / MAX ', i2s(g, g.get('SharkMax')), '   -   AUTO FILLS REMAINING FROM ENABLED SHARKS'), 120.0, 562.0, 784.0, 0.29, 1, PALE, 1.1)
        g.IF(g.get('GPMode27'), lambda: tx(g, 'UP/DOWN: ROW   LEFT/RIGHT: QTY   A: ON/OFF   B: DONE', 120.0, 635.0, 784.0, 0.27, 1, GOLD, 1.0))
        def foot_btn(bx, bw, lbl, is_gp_foc, on_go):
            in_f_ = g.expr('(MX >= %.1f) && (MX <= %.1f) && (MY >= 588.0) && (MY <= 630.0)' % (bx, bx + bw))
            hl_f_ = g.expr('a || b', a=in_f_, b=is_gp_foc)
            g.IF(hl_f_,
                 lambda: im(g, g.get('R32BtnGoldTex'), bx, 588.0, bx + bw, 630.0, c=(1.0, 1.0, 1.0, 1.0)),
                 lambda: im(g, g.get('R32BtnTex'), bx, 588.0, bx + bw, 630.0, c=(1.0, 1.0, 1.0, 0.96)))
            tx(g, lbl, bx + 8.0, 601.0, bw - 16.0, 0.38, 1, (1.0, g.pure(KM + ':SelectFloat', A=0.90, B=1.0, bPickA=hl_f_), g.pure(KM + ':SelectFloat', A=0.28, B=1.0, bPickA=hl_f_), 1.0), 1.2)
            g.IF(g.expr('(a && Click) || (b && GPAFire28)', a=in_f_, b=is_gp_foc), on_go)
        def do_shk_rst31():
            g.set('SharkRandom', 1); g.set('SharkMin', 2); g.set('SharkMax', 4); g.set('SharkDeny', 0); g.set('ShkCfgSum31', 0)
            g.FOR(0, 8, lambda qi: g.call(KA + ':Array_Set', TargetArray=g.get('SharkQty31'), Index=qi, Item=0, bSizeToFit=False))
            g.call(HCP + ':WriteSave'); g.play(SND('int_click'), 0.28)
        def do_shk_done31():
            g.set('ShkCfgOpen31', False); g.call(HCP + ':WriteSave'); g.play(SND('int_click'), 0.28)
        foot_btn(206.0, 220.0, 'RESET DEFAULT', g.expr('GPMode27 && (ShkCfgRow31 == 11) && (ShkCfgFoot31 == 0)'), do_shk_rst31)
        foot_btn(598.0, 220.0, 'DONE', g.expr('GPMode27 && (ShkCfgRow31 == 11) && (ShkCfgFoot31 == 1)'), do_shk_done31)
    g.IF(g.expr('(Screen == 1) && ShkCfgOpen31'), draw_shkcfg_modal31)
    def fire_():
        g.call(KS + ':PrintString', InString=g.pure(KStr + ':Concat_StrStr', A=g.pure(KStr + ':Concat_StrStr', A='[btn] screen ', B=g.pure(KStr + ':Conv_IntToString', InInt=g.get('Screen'))), B=g.pure(KStr + ':Concat_StrStr', A=' id ', B=g.pure(KStr + ':Conv_IntToString', InInt=g.get('PendingBtn')))), bPrintToScreen=False, bPrintToLog=True)
        g.call(HCP + ':HandleBtn', Id=g.get('PendingBtn'))
    g.IF(g.expr('PendingBtn >= 0'), fire_)
    g.IF(g.expr('Now < MenuMsgUntil'), lambda: tx(g, g.get('MenuMsg'), 0.0, 690.0, 1024.0, 0.36, 1, (1.0, 0.85, 0.2, 1.0), 2.0))
    # ---- MenuCam: live menu scene (maps/map_ui 'flyby' mover: 45 cm/s along the original waypoint loop, looking ahead) + Sharkopaedia model
    g = h_mcam
    dvr = g.get('DiverRef')
    def cam():
        n = g.pure(KA + ':Array_Length', TargetArray=g.get('MenuL'))
        d1 = g.expr('Now * 45.0 - floor(Now * 45.0 / MenuTot) * MenuTot')
        d2 = g.expr('Now * 45.0 + 300.0 - floor((Now * 45.0 + 300.0) / MenuTot) * MenuTot')
        g.set('MIdx', 0); g.set('MIdx2', 0)
        def seg(i):
            g.IF(g.expr('l <= d', l=aget(g, 'MenuL', i), d=d1), lambda: g.set('MIdx', i))
            g.IF(g.expr('l <= d', l=aget(g, 'MenuL', i), d=d2), lambda: g.set('MIdx2', i))
        g.FOR(0, g.expr('k - 2', k=n), seg)
        def at(idx, d):
            l0 = aget(g, 'MenuL', idx); l1 = aget(g, 'MenuL', g.expr('i + 1', i=idx))
            return g.pure(KM + ':VLerp', A=aget(g, 'MenuP', idx), B=aget(g, 'MenuP', g.expr('i + 1', i=idx)), Alpha=g.expr('(d - a) / max(1.0, b - a)', d=d, a=l0, b=l1))
        p = at(g.get('MIdx'), d1); q = at(g.get('MIdx2'), d2)
        g.call('/Script/Engine.Actor:K2_SetActorLocation', self=dvr, NewLocation=g.vsub(p, g.vec(0, 0, 64)), bSweep=False, bTeleport=True)
        rr = g.pure(KM + ':BreakRotator', InRot=g.pure(KM + ':Conv_VectorToRotator', InVec=g.vsub(q, p)))
        g.call('/Script/Engine.Controller:SetControlRotation', self=g.pure(GS + ':GetPlayerController', PlayerIndex=0), NewRotation=g.pure(KM + ':MakeRotator', Roll=0.0, Pitch=g.pure(KM + ':FClamp', Value=rr['Pitch'], Min=-25.0, Max=15.0), Yaw=rr['Yaw']))
        g.call('/Script/Engine.SceneComponent:SetVisibility', self=g.oget(dvr, 'GunMesh', DCP), bNewVisibility=False, bPropagateToChildren=True)
    ismain = g.pure(KStr + ':Contains', SearchIn=g.call(GS + ':GetCurrentLevelName', bRemovePrefixString=True)['ReturnValue'], Substring='MainMenu', bUseCase=False, bSearchFromEnd=False)
    g.IF(g.expr('(MenuTot > 0.0) && v && mm', v=g.pure(KS + ':IsValid', Object=dvr), mm=ismain), cam)
    def pa():
        def mk():
            b, tr = spawn(g, unreal.SkeletalMeshActor.static_class(), g.loc(dvr))
            fa = finish(g, b, tr)
            g.set('PaActor', g.castout(g.cast(fa['ReturnValue'], unreal.SkeletalMeshActor.static_class())))
        g.IF(g.expr('!v', v=g.pure(KS + ':IsValid', Object=g.get('PaActor'))), mk)
        pa_ = g.get('PaActor'); smc = g.oget(pa_, 'SkeletalMeshComponent', '/Script/Engine.SkeletalMeshActor')
        sp = aget(g, 'PaSp', g.get('PaIdx'))
        def setm():
            g.call('/Script/Engine.SkeletalMeshComponent:SetSkeletalMeshAsset', self=smc, NewMesh=g.oget(sp, 'SkMesh', SDP))
            g.FOR(0, g.expr('n - 1', n=g.pure('/Script/Engine.PrimitiveComponent:GetNumMaterials', self=smc)), lambda i_: g.call('/Script/Engine.PrimitiveComponent:SetMaterial', self=smc, ElementIndex=i_))   # qa11: paedia species change resets the material
            g.call('/Script/Engine.SceneComponent:K2_SetRelativeLocationAndRotation', self=smc, NewLocation=g.oget(sp, 'MeshOffset', SDP),
                   NewRotation=g.pure(KM + ':MakeRotator', Roll=0.0, Pitch=0.0, Yaw=g.oget(sp, 'MeshYaw', SDP)), bSweep=False, bTeleport=True)
            g.IF(g.pure(KS + ':IsValid', Object=g.oget(sp, 'SkAnim', SDP)), lambda: g.call('/Script/Engine.SkeletalMeshComponent:PlayAnimation', self=smc, NewAnimToPlay=g.oget(sp, 'SkAnim', SDP), bLooping=True))
            g.set('PaPrev', g.get('PaIdx'))
        g.IF(g.expr('(PaPrev != PaIdx) && v', v=g.pure(KS + ':IsValid', Object=sp)), setm)
        cr = g.pure('/Script/Engine.Controller:GetControlRotation', self=g.pure(GS + ':GetPlayerController', PlayerIndex=0))
        cb_ = g.pure(KM + ':BreakRotator', InRot=cr)
        fw = g.pure(KM + ':GetForwardVector', InRot=cr)
        # shark centred in the paedia viewing window (y 146..526 of 768: slightly above screen centre), slowly turning
        pa_loc75 = g.vadd(g.vadd(g.loc(dvr), g.vec(0, 0, 150)), g.vec(g.expr('700.0 * c', c=g.pure(KM + ':DegCos', A=cb_['Yaw'])), g.expr('700.0 * c', c=g.pure(KM + ':DegSin', A=cb_['Yaw'])), 0.0))
        g.call('/Script/Engine.Actor:K2_SetActorLocationAndRotation', self=pa_, NewLocation=pa_loc75,
               NewRotation=g.pure(KM + ':MakeRotator', Roll=0.0, Pitch=0.0, Yaw=g.expr('y + Now * 18.0', y=cb_['Yaw'])), bSweep=False, bTeleport=g.expr('!PaShown'))   # S28i: teleport only on the first shown frame
        g.call('/Script/Engine.Actor:SetActorHiddenInGame', self=pa_, bNewHidden=False); g.set('PaShown', True)
        # CAND75r8 Sharkopaedia studio showcase key light component (soft, non-inverse-square, follows PaActor anywhere on the menu flyby!)
        pl_loc75 = g.vadd(g.vadd(g.loc(dvr), g.vec(0, 0, 290)), g.vec(g.expr('340.0 * c', c=g.pure(KM + ':DegCos', A=cb_['Yaw'])), g.expr('340.0 * c', c=g.pure(KM + ':DegSin', A=cb_['Yaw'])), 0.0))
        g.call('/Script/Engine.SceneComponent:K2_SetWorldLocation', self=g.get('PaLightC75'), NewLocation=pl_loc75, bSweep=False, bTeleport=True)
        g.call('/Script/Engine.SceneComponent:SetVisibility', self=g.get('PaLightC75'), bNewVisibility=True, bPropagateToChildren=False)
    def nopa():
        g.IF(g.pure(KS + ':IsValid', Object=g.get('PaActor')), lambda: g.call('/Script/Engine.Actor:SetActorHiddenInGame', self=g.get('PaActor'), bNewHidden=True))
        g.call('/Script/Engine.SceneComponent:SetVisibility', self=g.get('PaLightC75'), bNewVisibility=False, bPropagateToChildren=False)
        g.set('PaShown', False); g.set('PaPrev', -1)   # S28i + R12: reset PaPrev so GameMode toggle refreshes mesh!
    g.IF(g.expr('(Screen == 7) && v', v=g.pure(KS + ':IsValid', Object=dvr)), pa, nopa)
    # ---- DrawGame (ghud.scr layout, FUN_1002d9c0 logic)
    g = h_game
    dv = lambda: g.get('DiverRef')
    D = lambda n: g.oget(dv(), n, DCP)
    def hud():
        # fix33: VIEW overlay drawn first (full viewport) so the HUD / compass / crosshair stay on top.
        # Goggles: dark dive-mask frame (lens area transparent, so the post-process mask-glass droplets show through), worn above water too.
        # Vignette: heavy black peripheral vignette, underwater only.
        def vov(tex):
            g.call(HUDP + ':DrawTexture', Texture=tex, ScreenX=0.0, ScreenY=0.0, ScreenW=g.get('VW'), ScreenH=g.get('VH'), TextureU=0.0, TextureV=0.0, TextureUWidth=1.0, TextureVHeight=1.0,
                   TintColor=g.pure(KM + ':MakeColor', R=1.0, G=1.0, B=1.0, A=1.0), BlendMode='BLEND_Translucent', Scale=1.0)
        def vov_gog75(tex):   # CAND75 UW: keep 16:9 dive mask lens & nose cutout unstretched on 21:9/32:9, fill rubber outer border seamlessly
            gw75_ = g.expr('min(VW, VH * 2.50)')
            gx75_ = g.expr('(VW - w) * 0.5', w=gw75_)
            def pad75_():
                bk_ = g.pure(KM + ':MakeColor', R=0.0, G=0.0, B=0.0, A=1.0)
                g.call(HUDP + ':DrawRect', RectColor=bk_, ScreenX=0.0, ScreenY=0.0, ScreenW=g.expr('x + 1.0', x=gx75_), ScreenH=g.get('VH'))
                g.call(HUDP + ':DrawRect', RectColor=bk_, ScreenX=g.expr('x + w - 1.0', x=gx75_, w=gw75_), ScreenY=0.0, ScreenW=g.expr('x + 1.0', x=gx75_), ScreenH=g.get('VH'))
            g.IF(g.expr('x > 0.5', x=gx75_), pad75_)
            g.call(HUDP + ':DrawTexture', Texture=tex, ScreenX=gx75_, ScreenY=0.0, ScreenW=gw75_, ScreenH=g.get('VH'), TextureU=0.0, TextureV=0.0, TextureUWidth=1.0, TextureVHeight=1.0,
                   TintColor=g.pure(KM + ':MakeColor', R=1.0, G=1.0, B=1.0, A=1.0), BlendMode='BLEND_Translucent', Scale=1.0)
        g.set('HudEnhOn', False)
        g.IF(g.pure(KS + ':IsValid', Object=g.get('GM')), lambda: g.set('HudEnhOn', g.oget(g.get('GM'), 'EnhOn', GCP)))
        enh_h9 = g.get('HudEnhOn')
        # CAND75r11/r12: Dynamic Scuba Mask Breath-Fog Condensation (pulses harder with low O2, low HP, or nearby stalking predator; drawn BEHIND rubber frame, Enhanced ONLY!)
        def mask_fog11():
            # R17: Calm, non-pulsing, depth-dimmed breath condensation (kills 00134 pulsing & 00137 overly bright mask fog!)
            o_11 = D('O2'); h_11 = D('Health'); dp_17 = D('DepthFt')
            low_o = g.pure(KM + ':FClamp', Value=g.expr('(45.0 - o) / 45.0', o=o_11), Min=0.0, Max=1.0)
            low_h = g.pure(KM + ':FClamp', Value=g.expr('(35.0 - h) / 35.0', h=h_11), Min=0.0, Max=1.0)
            lit17 = g.pure(KM + ':FClamp', Value=g.expr('1.0 - d / 55.0', d=dp_17), Min=0.0, Max=1.0)
            fa11_ = g.pure(KM + ':FClamp', Value=g.expr('(0.015 + 0.08 * lo + 0.06 * lh) * (0.40 + 0.60 * lt)', lo=low_o, lh=low_h, lt=lit17), Min=0.0, Max=0.14)
            gw11_ = g.expr('min(VW, VH * 2.50)'); gx11_ = g.expr('(VW - w) * 0.5', w=gw11_)
            g.call(HUDP + ':DrawTexture', Texture=g.get('ViewTexFog'), ScreenX=gx11_, ScreenY=0.0, ScreenW=gw11_, ScreenH=g.get('VH'), TextureU=0.0, TextureV=0.0, TextureUWidth=1.0, TextureVHeight=1.0,
                   TintColor=g.pure(KM + ':MakeColor', R=g.expr('0.10 + 0.30 * lt', lt=lit17), G=g.expr('0.14 + 0.32 * lt', lt=lit17), B=g.expr('0.18 + 0.34 * lt', lt=lit17), A=fa11_), BlendMode='BLEND_Translucent', Scale=1.0)
        g.IF(g.pure(KM + ':BooleanAND', A=enh_h9, B=g.pure(KM + ':BooleanAND', A=g.pure(KS + ':IsValid', Object=g.get('ViewTexFog')), B=g.expr('(GfxView == 1) && !a && !dd', a=D('CamAbove'), dd=D('Dead')))), mask_fog11)
        # CAND75r11: Dynamic Underwater Bite Blood-Glass Wash-Off (drawn BEHIND rubber mask frame, washes off over 7s, Enhanced ONLY!)
        def mask_bld11():
            lb11 = g.oget(g.get('GM'), 'LastBiteAt', GCP)
            bt11 = g.pure(KM + ':FClamp', Value=g.expr('0.78 * (1.0 - (Now - lb) / 7.0)', lb=lb11), Min=0.0, Max=0.78)
            hp11 = g.pure(KM + ':SelectFloat', A=0.34, B=0.0, bPickA=g.expr('h < 30.0', h=D('Health')))
            ba11 = g.pure(KM + ':FMax', A=bt11, B=hp11)
            g.IF(g.expr('a > 0.01', a=ba11), lambda: g.call(HUDP + ':DrawTexture', Texture=g.get('ViewTexBlood'), ScreenX=0.0, ScreenY=0.0, ScreenW=g.get('VW'), ScreenH=g.get('VH'), TextureU=0.0, TextureV=0.0, TextureUWidth=1.0, TextureVHeight=1.0,
                   TintColor=g.pure(KM + ':MakeColor', R=1.0, G=1.0, B=1.0, A=ba11), BlendMode='BLEND_Translucent', Scale=1.0))
        g.IF(g.pure(KM + ':BooleanAND', A=enh_h9, B=g.pure(KM + ':BooleanAND', A=g.pure(KS + ':IsValid', Object=g.get('ViewTexBlood')), B=g.expr('!dd', dd=D('Dead')))), mask_bld11)
        g.IF(g.expr('GfxView == 1'), lambda: vov_gog75(g.get('ViewTexG')))
        g.IF(g.expr('(GfxView == 2) && !a', a=D('CamAbove')), lambda: vov(g.get('ViewTexV')))
        # R22: Subtle deep-water peripheral pressure vignette past 115 ft (gentle 0.10 max so Crack Canyon stays clearly visible!)
        def dep_pres75():
            da75_ = g.pure(KM + ':FClamp', Value=g.expr('(df - 115.0) / 160.0 * 0.10', df=D('DepthFt')), Min=0.0, Max=0.10)
            g.call(HUDP + ':DrawTexture', Texture=g.get('ViewTexV'), ScreenX=0.0, ScreenY=0.0, ScreenW=g.get('VW'), ScreenH=g.get('VH'), TextureU=0.0, TextureV=0.0, TextureUWidth=1.0, TextureVHeight=1.0,
                   TintColor=g.pure(KM + ':MakeColor', R=1.0, G=1.0, B=1.0, A=da75_), BlendMode='BLEND_Translucent', Scale=1.0)
        g.IF(g.expr('e && (GfxView != 2) && !a && (df > 115.0)', e=enh_h9, a=D('CamAbove'), df=D('DepthFt')), dep_pres75)
        # CAND75r9: Low-O2 (< 45 s) progressive tunnel-vision darkening (Enhanced ONLY!)
        def low_o2_9():
            oa9_ = g.pure(KM + ':FClamp', Value=g.expr('(45.0 - o) / 45.0 * 0.42', o=D('O2')), Min=0.0, Max=0.42)
            g.call(HUDP + ':DrawTexture', Texture=g.get('ViewTexV'), ScreenX=0.0, ScreenY=0.0, ScreenW=g.get('VW'), ScreenH=g.get('VH'), TextureU=0.0, TextureV=0.0, TextureUWidth=1.0, TextureVHeight=1.0,
                   TintColor=g.pure(KM + ':MakeColor', R=0.04, G=0.06, B=0.10, A=oa9_), BlendMode='BLEND_Translucent', Scale=1.0)
        g.IF(g.expr('e && !a && !dd && (o < 45.0)', e=enh_h9, a=D('CamAbove'), dd=D('Dead'), o=D('O2')), low_o2_9)
        # CAND75r9: Critical Injury (HP < 30) subtle pulsing arterial edge vignette (Enhanced ONLY!)
        def low_hp_9():
            ha9_ = g.expr('0.18 + 0.16 * (0.5 + 0.5 * sin(Now * 5.2))')
            g.call(HUDP + ':DrawTexture', Texture=g.get('ViewTexV'), ScreenX=0.0, ScreenY=0.0, ScreenW=g.get('VW'), ScreenH=g.get('VH'), TextureU=0.0, TextureV=0.0, TextureUWidth=1.0, TextureVHeight=1.0,
                   TintColor=g.pure(KM + ':MakeColor', R=0.68, G=0.05, B=0.05, A=ha9_), BlendMode='BLEND_Translucent', Scale=1.0)
        g.IF(g.expr('e && !dd && (h < 30.0)', e=enh_h9, dd=D('Dead'), h=D('Health')), low_hp_9)
        # CAND75r14: Static ViewTexDrop removed -> photorealistic refracting M_PP_MaskGlass droplets render cleanly INSIDE mask lens!
        def enhfx_():   # ENH19b: air-bladder ascent bubble wash (GM EnhFX / EnhLit from BP_EnhTools): veil + 3 parallax layers (big near / mid / fizz)
            # ENH19c (author): lit wash less milky - sea-teal veil + cooler, dimmer bubble tint (same layers / alphas = same density); dark branch unchanged
            f_ = g.oget(g.get('GM'), 'EnhFX', GCP)
            def wash_():
                lit_ = g.oget(g.get('GM'), 'EnhLit', GCP)
                br_ = g.pure(KM + ':SelectFloat', A=1.0, B=0.07, bPickA=lit_)   # dark water + flashlight off: bubbles stay dark
                am_ = g.pure(KM + ':SelectFloat', A=1.0, B=0.55, bPickA=lit_)
                vc_ = lambda lv, dk: g.pure(KM + ':SelectFloat', A=lv, B=dk, bPickA=lit_)   # ENH19c: lit veil = deep sea-teal, dark veil = ENH19b value
                g.call(HUDP + ':DrawRect', RectColor=g.pure(KM + ':MakeColor', R=vc_(0.03, 0.049), G=vc_(0.13, 0.0574), B=vc_(0.18, 0.063), A=g.expr('f * v', f=f_, v=g.pure(KM + ':SelectFloat', A=0.3, B=0.3, bPickA=lit_))),
                       ScreenX=0.0, ScreenY=0.0, ScreenW=g.get('VW'), ScreenH=g.get('VH'))
                for k_, a_, u_, sp_, ws_ in ((2.8, 0.60, 0.11, 0.45, 1.3), (1.5, 0.62, 0.53, 0.50, 1.9), (0.8, 0.55, 0.27, 0.70, 2.6)):
                    w_ = g.pure(KM + ':Sin', A=g.expr('Now * %.2f' % ws_))
                    g.call(HUDP + ':DrawTexture', Texture=g.get('EnhBubTex'), ScreenX=0.0, ScreenY=0.0, ScreenW=g.get('VW'), ScreenH=g.get('VH'),
                           TextureU=g.expr('%.2f + w * 0.015' % u_, w=w_), TextureV=g.expr('Now * %.2f' % sp_), TextureUWidth=g.expr('%.4f * VW / max(VH, 1.0)' % (1.5 / k_)), TextureVHeight=round(1.5 / k_, 4),
                           TintColor=g.pure(KM + ':MakeColor', R=vc_(0.80, 0.0644), G=vc_(0.90, 0.0679), B=vc_(1.0, 0.07), A=g.expr('f * %.2f * m' % a_, f=f_, m=am_)), BlendMode='BLEND_Translucent', Scale=1.0)   # ENH19c tint
            g.IF(g.expr('(f > 0.01) && v', f=f_, v=g.pure(KS + ':IsValid', Object=g.get('EnhBubTex'))), wash_)
        g.IF(g.pure(KS + ':IsValid', Object=g.get('GM')), enhfx_)
        # bottom-left cluster stays anchored bottom-left at any aspect ratio (uniform 4:3 scale)
        g.set('OX', 0.0); g.set('OY', g.expr('VH - 768.0*SY'))
        im(g, T_(g, 0), 10.0, 568.0, 266.0, 632.0); im(g, T_(g, 1), 10.0, 632.0, 266.0, 760.0); im(g, T_(g, 2), 266.0, 632.0, 394.0, 760.0)
        oi = g.pure(KM + ':SelectInt', A=0, B=g.pure(KM + ':SelectInt', A=1, B=2, bPickA=g.expr('o > 60.0', o=D('O2'))), bPickA=g.expr('o > 180.0', o=D('O2')))
        im(g, T_(g, g.expr('3 + k', k=oi)), 70.0, 677.0, 134.0, 741.0); im(g, T_(g, g.expr('6 + k', k=oi)), 166.0, 677.0, 230.0, 741.0)
        im(g, T_(g, 11), 240.0, 726.0, 368.0, 742.0)
        hf = g.expr('max(0.0, min(1.0, h / 100.0))', h=D('Health'))
        im(g, T_(g, 12), 250.0, 726.0, g.expr('250.0 + 108.0*f', f=hf), 742.0, 0.0, 0.0, hf, 1.0,
           (g.expr('(255.0 - 235.0*f)/255.0', f=hf), g.expr('(20.0 + 235.0*f)/255.0', f=hf), 20.0 / 255.0, 1.0))
        im(g, T_(g, 10), 208.0, 726.0, 224.0, 742.0)
        ang = g.expr('(h + 270.0) * 0.0174533', h=D('Heading'))
        sn = g.pure(KM + ':Sin', A=ang); cs = g.pure(KM + ':Cos', A=ang)
        bx_ = g.expr('143.0 + c*57.0 - 4.0', c=cs)
        by_ = g.expr('668.0 + s*r - 4.0', s=sn, r=g.pure(KM + ':SelectFloat', A=51.0, B=49.0, bPickA=g.expr('s > 0.0', s=sn)))
        im(g, T_(g, 9), bx_, by_, g.expr('x + 8.0', x=bx_), g.expr('y + 8.0', y=by_))
        deg = g.pure(KStr + ':Concat_StrStr', A=i2s(g, ftr(g, D('Heading'))), B=chr(176))
        # CAND75r6 GUI POLISH: crisp subtle shadow behind HUD readouts so every digit stays readable in sunlit reefs & pitch-black depths
        tx(g, deg, 116.0, 637.0, 60.0, 0.65, 0, (0.0, 0.0, 0.0, 0.72))
        tx(g, deg, 115.0, 636.0, 60.0, 0.65)
        o2i = ftr(g, D('O2'))
        mm = g.pure(KM + ':Divide_IntInt', A=o2i, B=60); ss = g.pure(KM + ':Percent_IntInt', A=o2i, B=60)
        pad = g.pure(KM + ':SelectString', A='0', B='', bPickA=g.expr('s < 10', s=ss))
        o2s_ = cat(g, i2s(g, mm), ':', pad, i2s(g, ss))
        tx(g, o2s_, 114.0, 659.0, 60.0, 0.65, 0, (0.0, 0.0, 0.0, 0.72))
        tx(g, o2s_, 113.0, 658.0, 60.0, 0.65)
        deps_ = cat(g, i2s(g, ftr(g, D('DepthFt'))), ' ft')
        tx(g, deps_, 114.0, 681.0, 62.0, 0.65, 0, (0.0, 0.0, 0.0, 0.72))
        tx(g, deps_, 113.0, 680.0, 62.0, 0.65)
        im(g, g.oget(D('W'), 'HudIconTex', CP('BP_WeaponData') if False else '%s/Data/BP_WeaponData.BP_WeaponData_C' % CORE), 262.0, 629.0, 390.0, 757.0)
        ws = D('WState')
        li = g.pure(KM + ':SelectInt', A=15, B=g.pure(KM + ':SelectInt', A=17, B=g.pure(KM + ':SelectInt', A=14,
                    B=g.pure(KM + ':SelectInt', A=16, B=14, bPickA=g.expr('f < 0.5', f=g.pure(KM + ':Fraction', A=g.expr('Now*2.5')))), bPickA=g.expr('w == 1', w=ws)), bPickA=g.expr('w < 0', w=ws)), bPickA=g.expr('w == 0', w=ws))
        im(g, T_(g, li), 364.0, 660.0, 380.0, 680.0)
        g.IF(g.expr('w == 2', w=ws), lambda: (tx(g, i2s(g, g.pure(KM + ':FCeil', A=D('WTimer'))), 283.0, 703.0, 16.0, 0.4, 1, (0.0, 0.0, 0.0, 0.72)), tx(g, i2s(g, g.pure(KM + ':FCeil', A=D('WTimer'))), 282.0, 702.0, 16.0, 0.4, 1)))   # UILAYOUT C3 + CAND75r8 contrast shadow
        g.FOR(1, g.pure(KM + ':Min', A=D('Ammo'), B=12), lambda i: im(g, T_(g, 13), g.expr('280.0 + (i - 1)*8.0', i=i), 660.0, g.expr('288.0 + (i - 1)*8.0', i=i), 676.0))
        def draw_enh_line30():
            el30_ = g.oget(g.get('GM'), 'EnhLine', GCP)
            def enh_gp30():
                # Native Xbox glyphs: (X) Use Tool + (D-PAD) Cycle + (RS) Flashlight
                g.IF(g.pure(KS + ':IsValid', Object=g.get('XboxGlyphTex')), lambda: (
                    im(g, g.get('XboxGlyphTex'), 12.0, 541.0, 34.0, 563.0, 0.50, 0.0, 0.25, 0.5),
                    im(g, g.get('XboxGlyphTex'), 12.0, 515.0, 34.0, 537.0, 0.50, 0.5, 0.25, 0.5),
                ))
                tx(g, g.pure(KStr + ':Replace', SourceString=el30_, From='B ', To='', SearchCase='IgnoreCase'), 38.0, 546.0, 0.0, 0.5, 0, (1.0, 0.88, 0.12, 1.0), 2.0)
                tx(g, g.pure(KM + ':SelectString', A='LIGHT ON', B='LIGHT', bPickA=D('LightOn')), 38.0, 520.0, 0.0, 0.44, 0, (0.78, 0.92, 1.0, 0.95), 1.8)
            g.IF(g.get('GPMode27'), enh_gp30, lambda: tx(g, el30_, 14.0, 546.0, 0.0, 0.5, 0, (1.0, 0.88, 0.12, 1.0), 2.0))
        g.IF(g.pure(KS + ':IsValid', Object=g.get('GM')), lambda: g.IF(g.oget(g.get('GM'), 'EnhOn', GCP), draw_enh_line30))   # ENH19 + R30 native Xbox glyphs
        g.set('OX', g.expr('(VW - 1024.0*SX) / 2.0')); g.set('OY', g.expr('(VH - 768.0*SY) / 2.0'))
        # Hide crosshair during shark jaws grab, death fin-drop linger, or Dev Studio / Bug Reporter so immersion stays 100% pure!
        g.IF(g.expr('!q_gb && !q_dd && !BugMode && !q_dv', q_gb=D('Grabbed'), q_dd=D('Dead'), q_dv=g.oget(g.get('GM'), 'DevOn', GCP)), lambda: im(g, T_(g, 19), 496.0, 368.0, 528.0, 400.0))
        sh = D('SpottedShark')
        def boss():
            # gboss.scr: species portrait + health bar, anchored bottom-right
            g.set('OX', g.expr('VW - 1024.0*SX')); g.set('OY', g.expr('VH - 768.0*SY'))
            spn = g.pure(KS + ':GetObjectName', Object=g.oget(sh, 'Species', SCP))
            def sk(el, i):
                g.IF(g.pure(KStr + ':Contains', SearchIn=spn, Substring=el, bUseCase=False, bSearchFromEnd=False), lambda: g.set('BossTex', aget(g, 'SpIcon', i)))
            g.FOREACH(g.get('SpKey'), sk)
            im(g, g.get('BossTex'), 850.0, 680.0, 978.0, 744.0)
            f = g.expr('max(0.0, min(1.0, a / b))', a=g.oget(sh, 'HP', SCP), b=g.oget(sh, 'HPMax', SCP))
            im(g, T_(g, 20), 850.0, 690.0, 977.0, 697.0); im(g, T_(g, 21), 850.0, 690.0, g.expr('850.0 + 127.0*f', f=f), 697.0, 0.0, 0.0, f, 1.0)
        g.IF(g.pure(KS + ':IsValid', Object=sh), boss)
        g.set('OX', g.expr('(VW - 1024.0*SX) / 2.0')); g.set('OY', g.expr('(VH - 768.0*SY) / 2.0'))
        def stc_msg_():   # STC31 drop banners style C (author): stencil face + 2 soft navy shadow layers, fade over the last 0.75 s
            a_ = g.expr('max(0.0, min(1.0, (u - Now) / 0.75))', u=D('MsgUntil'))
            tx(g, D('MsgText'), 0.0, 300.0, 1024.0, 0.73, 3, (0.0, 0.0, 0.08, g.expr('0.58*a', a=a_)), 1.0)
            tx(g, D('MsgText'), -6.0, 294.0, 1024.0, 0.73, 3, (0.0, 0.0, 0.08, g.expr('0.58*a', a=a_)), 1.0)
            tx(g, D('MsgText'), -4.0, 295.0, 1024.0, 0.73, 2, (1.0, 1.0, 1.0, a_), 1.0)
        g.IF(g.expr('Now < u', u=D('MsgUntil')), stc_msg_)
        def objp_():   # C1 career (ui/gobjectives.scr): "Mission objectives" panel for the first 12 s of a career mission and while F1 is held
            cx_ = g.oget(g.get('GM'), 'CareerIdx', GCP)
            im(g, g.get('R32TipTex'), 128.0, 274.0, 896.0, 494.0, c=(1.0, 1.0, 1.0, 0.96))
            tx(g, 'Mission objectives', 137.0, 290.0, 750.0, 0.6, 1, (1.0, 0.85, 0.2, 1.0), 2.0)
            ol_ = g.pure(KStr + ':ParseIntoArray', SourceString=aget(g, 'CarObj', cx_), Delimiter='|', CullEmptyStrings=False)
            g.FOREACH(ol_, lambda el, i: tx(g, el, 157.0, g.expr('332.0 + i*18.0', i=i), 710.0, 0.5, 0, (1.0, 1.0, 1.0, 1.0), 2.0))
            tx(g, g.pure(KM + ':SelectString', A='[Hold VIEW to see the mission objective again]', B='[Press F1 to see the mission objective again]', bPickA=g.get('GPMode27')), 137.0, 462.0, 750.0, 0.4, 0, (0.7, 0.85, 1.0, 1.0), 2.0)
        g.IF(g.expr('(c >= 0) && ((Now < 12.0) || f || gb) && (Now >= u)', u=D('MsgUntil'), c=g.oget(g.get('GM'), 'CareerIdx', GCP), f=g.pure('/Script/Engine.PlayerController:IsInputKeyDown', self=g.pure(GS + ':GetPlayerController', PlayerIndex=0), Key='F1'), gb=g.pure('/Script/Engine.PlayerController:IsInputKeyDown', self=g.pure(GS + ':GetPlayerController', PlayerIndex=0), Key='Gamepad_Special_Left')), objp_)
        def flash():
            fa29_ = g.pure(KM + ':SelectFloat', A=0.32, B=1.0, bPickA=D('Dead'))
            im(g, T_(g, 18), g.expr('0.0 - OX/SX'), g.expr('0.0 - OY/SY'), g.expr('(VW - OX)/SX'), g.expr('(VH - OY)/SY'), 0.0, 0.0, 1.0, 1.0, (1.0, 1.0, 1.0, g.expr('a * k * t / max(d, 0.01)', a=D('FlashA'), k=fa29_, t=D('FlashT'), d=D('FlashDur'))))
        g.IF(g.expr('t > 0.0', t=D('FlashT')), flash)
        def g29hud():   # CAND75r6 GRAB HUD: pure terrifying 3D jaws thrashing — ZERO flashing white screen, ZERO arcade "mash to break free" text/bar!
            e_ = g.expr('Now - t', t=D('GrabT0')); h_ = g.expr('Now - t', t=D('GrabHitT')); gb_ = b2f(g, D('Grabbed'))
            x0_ = g.expr('0.0 - OX/SX'); y0_ = g.expr('0.0 - OY/SY'); x1_ = g.expr('(VW - OX)/SX'); y1_ = g.expr('(VH - OY)/SY')
            # Violent underwater bubble churn & bloody foam wash whipping across the lower mask while thrashed in the jaws
            # R20: Draw G29Churn in 3 strictly 1:1 square panels (W == H == sq_, SX == SY) so bubbles NEVER stretch into ovals at 16:9 or 21:9!
            sq_ = g.expr('y1 - 140.0', y1=y1_)
            ca20_ = g.expr('0.68 * w * max(0.0, min(1.0, (2.7 - e) / 0.35))', w=gb_, e=e_)
            fr_ = ftr(g, g.expr('min(63.0, max(0.0, e * 28.0))', e=e_))
            for x1_e_, x2_e_, f_sh_ in (('512.0 - 1.5 * s', '512.0 - 0.5 * s', 21), ('512.0 - 0.5 * s', '512.0 + 0.5 * s', 0), ('512.0 + 0.5 * s', '512.0 + 1.5 * s', 43)):
                fi_ = g.pure(KM + ':Percent_IntInt', A=g.expr('f + %d' % f_sh_, f=fr_), B=64)
                ri_ = g.pure(KM + ':Divide_IntInt', A=fi_, B=8)
                ci_ = g.pure(KM + ':Percent_IntInt', A=fi_, B=8)
                im(g, g.get('G29Churn'),
                   g.expr(x1_e_, s=sq_), 140.0,
                   g.expr(x2_e_, s=sq_), y1_,
                   g.expr('c * 0.125', c=ci_), g.expr('r * 0.125', r=ri_), 0.125, 0.125,
                   (0.95, 0.86, 0.86, ca20_))
            ff_ = ftr(g, g.expr('min(15.0, max(0.0, h * 22.0))', h=h_)); fw_ = ftr(g, g.expr('min(3.0, max(0.0, h * 22.0 / 4.0))', h=h_)); fc_ = g.expr('f - r * 4', f=ff_, r=fw_)
            g.IF(g.expr('h < 0.75', h=h_), lambda: im(g, g.get('G29Foam'), 190.0, 250.0, 834.0, 894.0, g.expr('c * 0.25', c=fc_), g.expr('r * 0.25', r=fw_), 0.25, 0.25, (0.92, 0.78, 0.78, g.expr('0.58 * (1.0 - h / 0.75)', h=h_))))
            # Deep dark-arterial crimson blood vignette around mask perimeter (smooth organic pulse with jaw clamps — ZERO strobe flash!)
            hq35_ = lambda n35: g.pure(KM + ':BooleanAND', A=g.expr('q > 0.5', q=D('G35Q')), B=g.pure(KS + ':IsValid', Object=g.get(n35)))
            va_ = g.expr('min(0.92, (0.48 * w + 0.26 * w * (0.5 + 0.5 * sin(e * 7.5)) + 0.34 * max(0.0, 1.0 - h / 0.55)) * max(0.0, min(1.0, (3.0 - e) / 0.45)))', w=gb_, e=e_, h=h_)
            g.IF(hq35_('G35Vig'),
                 lambda: im(g, g.get('G35Vig'), x0_, y0_, x1_, y1_, 0.0, 0.0, 1.0, 1.0, (0.72, 0.14, 0.14, va_)),
                 lambda: im(g, g.get('G29Vig'), x0_, y0_, x1_, y1_, 0.0, 0.0, 1.0, 1.0, (0.72, 0.14, 0.14, va_)))
        g.IF(g.pure(KM + ':BooleanAND', A=g.expr('(Now - t) < 3.0', t=D('GrabT0')), B=g.pure(KS + ':IsValid', Object=g.get('G29Vig'))), g29hud)   # GRAB29
    g.IF(g.expr('dv && !(gm && hh)', dv=g.pure(KS + ':IsValid', Object=g.get('DiverRef')), gm=g.pure(KS + ':IsValid', Object=g.get('GM')), hh=g.oget(g.get('GM'), 'DevHideHUD', GCP)), hud)
    # ---- CAND75r5: DrawDev (F8 Paused 5-Tab Mouse+Keyboard Dev Studio + Live Telemetry + F12 Interactive Circle & Note Bug Reporter!)
    g = h_dev
    pc_d = lambda: g.pure(GS + ':GetPlayerController', PlayerIndex=0)
    jp_d = lambda k: g.pure('/Script/Engine.PlayerController:WasInputKeyJustPressed', self=pc_d(), Key=k)
    dn_d = lambda k: g.pure('/Script/Engine.PlayerController:IsInputKeyDown', self=pc_d(), Key=k)
    def set_dev_ui(open_ui, paused_ui):
        g.call(GS + ':SetGamePaused', bPaused=paused_ui)
        g.set('bShowMouseCursor', open_ui, '/Script/Engine.PlayerController', target=pc_d())
        g.IF(open_ui,
             lambda: g.call('/Script/UMG.WidgetBlueprintLibrary:SetInputMode_GameAndUIEx', PlayerController=pc_d(), InMouseLockMode='DoNotLock', bHideCursorDuringCapture=False),
             lambda: g.call('/Script/UMG.WidgetBlueprintLibrary:SetInputMode_GameOnly', PlayerController=pc_d()))
    def draw_circle_hud(cx, cy, cr, col=(1.0, 0.16, 0.12, 1.0), thick=3.0):
        lc_ = g.pure(KM + ':MakeColor', R=col[0], G=col[1], B=col[2], A=col[3])
        def seg(k):
            a0 = g.expr('q_k * 0.26179939', q_k=k)
            a1 = g.expr('(q_k + 1) * 0.26179939', q_k=k)
            x0 = g.expr('OX + (q_cx + q_cr * cos(q_a)) * SX', q_cx=cx, q_cr=cr, q_a=a0)
            y0 = g.expr('OY + (q_cy + q_cr * sin(q_a)) * SY', q_cy=cy, q_cr=cr, q_a=a0)
            x1 = g.expr('OX + (q_cx + q_cr * cos(q_a)) * SX', q_cx=cx, q_cr=cr, q_a=a1)
            y1 = g.expr('OY + (q_cy + q_cr * sin(q_a)) * SY', q_cy=cy, q_cr=cr, q_a=a1)
            g.call(HUDP + ':DrawLine', StartScreenX=x0, StartScreenY=y0, EndScreenX=x1, EndScreenY=y1, LineColor=lc_, LineThickness=thick)
        g.FOR(0, 23, seg)
    def dev_body():
        gm_ = g.get('GM')
        g.set('DevRNow', g.pure(GS + ':GetRealTimeSeconds'))
        # ---- F8 toggle Dev Studio (pauses game by default + unlocks mouse cursor!)
        def tog_dev():
            g.oset(gm_, 'DevOn', g.expr('!q_on', q_on=g.oget(gm_, 'DevOn', GCP)), GCP)
            g.set('DevDragI', -1)
            # IMPORTANT: read stored DevOn AFTER oset (pure expr !DevOn would re-evaluate inverted!)
            g.IF(g.oget(gm_, 'DevOn', GCP), lambda: set_dev_ui(True, g.oget(gm_, 'DevPaused', GCP)), lambda: set_dev_ui(False, False))
            g.play(SND('int_click'), 0.35)
        # ---- F8 toggle Developer Settings (R34: gated on Settings -> Performance -> Developer Settings [F8] == ENABLED!)
        g.IF(g.expr('q_f8 && !BugMode && ((DevMenu34 == 1) || q_on)', q_f8=jp_d('F8'), q_on=g.oget(gm_, 'DevOn', GCP)), tog_dev)
        # ---- F9 launch Interactive Bug Reporter (gated on Developer Settings enabled; F12 is always standalone instant screenshot!)
        def start_bug():
            g.set('BugFromDev', g.oget(gm_, 'DevOn', GCP))
            g.oset(gm_, 'DevOn', False, GCP)
            g.set('BugMode', True); g.set('BugSnapF', 0); g.set('BugDrag', False); g.set('BugNote', '')
            g.call(KA + ':Array_Clear', TargetArray=g.get('BugCX'))
            g.call(KA + ':Array_Clear', TargetArray=g.get('BugCY'))
            g.call(KA + ':Array_Clear', TargetArray=g.get('BugCR'))
            set_dev_ui(True, True)
            g.play(SND('int_click'), 0.40)
        g.IF(g.expr('q_f9 && !BugMode && !q_on && (DevMenu34 == 1)', q_f9=jp_d('F9'), q_on=g.oget(gm_, 'DevOn', GCP)), start_bug)
        # ---- Persistent green toast notification (works while paused via DevRNow!)
        tu_ = g.oget(gm_, 'DevToastUntil', GCP)
        def show_toast():
            g.call(HUDP + ':DrawRect', RectColor=g.pure(KM + ':MakeColor', R=0.02, G=0.16, B=0.09, A=0.88), ScreenX=g.expr('OX + 14.0*SX'), ScreenY=g.expr('OY + 556.0*SY'), ScreenW=g.expr('448.0*SX'), ScreenH=g.expr('26.0*SY'))
            tx(g, g.oget(gm_, 'DevToast', GCP), 22.0, 561.0, 434.0, 0.30, 1, (0.45, 1.0, 0.65, 1.0), 1.0)
        g.IF(g.expr('(DevRNow < q_t) && !BugMode', q_t=tu_), show_toast)
        # ====================================================================
        # PART 1: INTERACTIVE PAUSED BUG REPORTER (F12 — CIRCLE AREAS + TYPE NOTE + ANNOTATED SHOT + SAVE!)
        # ====================================================================
        def bug_ui():
            # Count active sharks for forensic stamp
            g.call(GS + ':GetAllActorsOfClass', ActorClass=Sc.get_path_name()); shb_ = N(g, g.cur.get_owning_node())
            g.set('BugShCnt', g.pure(KA + ':Array_Length', TargetArray=shb_['OutActors']))
            # Draw all saved red circles + numbered tags #1, #2, ...
            nc_ = g.pure(KA + ':Array_Length', TargetArray=g.get('BugCX'))
            def dr_c(ci):
                ccx = aget(g, 'BugCX', ci)['Item']; ccy = aget(g, 'BugCY', ci)['Item']; ccr = aget(g, 'BugCR', ci)['Item']
                draw_circle_hud(ccx, ccy, ccr, (1.0, 0.14, 0.10, 0.96), 3.2)
                draw_circle_hud(ccx, ccy, g.expr('q_r + 2.5', q_r=ccr), (1.0, 0.85, 0.15, 0.65), 1.5)
                tx(g, cat(g, '#', i2s(g, g.expr('q_i + 1', q_i=ci))), g.expr('q_x + q_r * 0.72', q_x=ccx, q_r=ccr), g.expr('q_y - q_r * 0.72 - 14.0', q_y=ccy, q_r=ccr), 48.0, 0.34, 1, (1.0, 0.92, 0.20, 1.0), 1.0)
            g.IF(g.expr('q_nc > 0', q_nc=nc_), lambda: g.FOR(0, g.expr('q_nc - 1', q_nc=nc_), dr_c))
            # Build forensic diagnostic summary string
            pw_b = g.pure(GS + ':GetPlayerPawn', PlayerIndex=0)
            pl_b = g.pure('/Script/Engine.Actor:K2_GetActorLocation', self=pw_b)
            pb_b = g.brk(pl_b)
            pr_b = g.pure('/Script/Engine.Pawn:GetControlRotation', self=pw_b)
            dep_b = g.pure(KM + ':Round', A=g.oget(g.get('DiverRef'), 'DepthFt', DCP))
            spd_b = g.pure(KM + ':Round', A=g.pure(KM + ':VSize', A=g.pure('/Script/Engine.Actor:GetVelocity', self=pw_b)))
            pr_brk = g.pure(KM + ':BreakRotator', InRot=pr_b)
            diag_s = cat(g, 'BUG REPORT - ', g.oget(gm_, 'DevLvl', GCP), ' - POS(', i2s(g, g.pure(KM + ':Round', A=pb_b['X'])), ',', i2s(g, g.pure(KM + ':Round', A=pb_b['Y'])), ',', i2s(g, g.pure(KM + ':Round', A=pb_b['Z'])), ') ROT(', i2s(g, g.pure(KM + ':Round', A=pr_brk['Pitch'])), ',', i2s(g, g.pure(KM + ':Round', A=pr_brk['Yaw'])), ') - DEPTH ', i2s(g, dep_b), 'FT - SHARKS:', i2s(g, g.get('BugShCnt')))
            # Two-frame clean annotated capture state machine (BugSnapF == 1 -> draw clean stamp + Shot + save; BugSnapF == 2 -> close & toast)
            def do_snap_finish():
                g.set('BugSnapF', 0); g.set('BugMode', False)
                g.IF(g.get('BugFromDev'),
                     lambda: (g.oset(gm_, 'DevOn', True, GCP), set_dev_ui(True, g.oget(gm_, 'DevPaused', GCP))),
                     lambda: set_dev_ui(False, False))
                g.oset(gm_, 'DevToast', 'BUG REPORT + ANNOTATED SCREENSHOT SAVED!', GCP)
                g.oset(gm_, 'DevToastUntil', g.expr('DevRNow + 5.5'), GCP)
            def do_snap_capture():
                # Clean forensic footer bar burned right onto the screenshot alongside author red circles!
                g.call(HUDP + ':DrawRect', RectColor=g.pure(KM + ':MakeColor', R=0.02, G=0.03, B=0.06, A=0.88), ScreenX=g.expr('OX + 8.0*SX'), ScreenY=g.expr('OY + 706.0*SY'), ScreenW=g.expr('1008.0*SX'), ScreenH=g.expr('56.0*SY'))
                tx(g, diag_s, 18.0, 712.0, 988.0, 0.27, 1, (1.0, 0.85, 0.25, 1.0), 1.0)
                tx(g, cat(g, 'NOTE: ', g.get('BugNote')), 18.0, 734.0, 988.0, 0.34, 1, (1.0, 1.0, 1.0, 1.0), 1.0)
                g.call(KS + ':ExecuteConsoleCommand', Command='Shot', SpecificPlayer=pc_d())
                # Save structured BP_BugReportSave slot + print full [DEV_BUG_REPORT] line!
                bslot_ = cat(g, 'BugReport_', g.oget(gm_, 'DevLvl', GCP), '_', i2s(g, g.pure(KM + ':Round', A=g.get('DevRNow'))))
                bc_ = g.cast(g.call(GS + ':CreateSaveGameObject', SaveGameClass=BRP)['ReturnValue'], BRc, 'SaveGame', unreal.SaveGame)
                bo_ = g.castout(bc_)
                g.oset(gm_, 'DevBugSav', bo_, GCP)
                g.oset(bo_, 'LevelName', g.oget(gm_, 'DevLvl', GCP), BRP)
                g.oset(bo_, 'Note', g.get('BugNote'), BRP)
                g.oset(bo_, 'PlayerLoc', pl_b, BRP)
                g.oset(bo_, 'PlayerRot', pr_b, BRP)
                g.oset(bo_, 'DepthFt', g.oget(g.get('DiverRef'), 'DepthFt', DCP), BRP)
                g.oset(bo_, 'SpeedCmS', g.pure(KM + ':VSize', A=g.pure('/Script/Engine.Actor:GetVelocity', self=pw_b)), BRP)
                g.oset(bo_, 'SharkCount', g.get('BugShCnt'), BRP)
                g.oset(bo_, 'Vals', g.oget(gm_, 'DevVals', GCP), BRP)
                g.oset(bo_, 'CircX', g.get('BugCX'), BRP)
                g.oset(bo_, 'CircY', g.get('BugCY'), BRP)
                g.oset(bo_, 'CircR', g.get('BugCR'), BRP)
                g.call(GS + ':SaveGameToSlot', SaveGameObject=bo_, SlotName=bslot_, UserIndex=0)
                g.call(KS + ':PrintString', InString=cat(g, '[DEV_BUG_REPORT] slot=', bslot_, ' ', diag_s, ' | CIRCLES=', i2s(g, nc_), ' | NOTE=', g.get('BugNote')), bPrintToScreen=False, bPrintToLog=True)
                g.set('BugSnapF', 2)
            def do_bug_edit():
                # Interactive circle drag (LMB in middle canvas y=44..692)
                lmb_ = dn_d('LeftMouseButton')
                in_canv_ = g.expr('(MY > 44.0) && (MY < 692.0)')
                g.IF(g.expr('Click && q_ic && !BugDrag', q_ic=in_canv_), lambda: (g.set('BugDrag', True), g.set('BugDragX', g.get('MX')), g.set('BugDragY', g.get('MY'))))
                def while_drag():
                    dr_r = g.pure(KM + ':Sqrt', A=g.expr('(MX - BugDragX)*(MX - BugDragX) + (MY - BugDragY)*(MY - BugDragY)'))
                    draw_circle_hud(g.get('BugDragX'), g.get('BugDragY'), dr_r, (1.0, 0.90, 0.15, 0.95), 2.8)
                    def end_drag():
                        g.set('BugDrag', False)
                        def add_c():
                            g.call(KA + ':Array_Add', TargetArray=g.get('BugCX'), NewItem=g.get('BugDragX'))
                            g.call(KA + ':Array_Add', TargetArray=g.get('BugCY'), NewItem=g.get('BugDragY'))
                            g.call(KA + ':Array_Add', TargetArray=g.get('BugCR'), NewItem=dr_r)
                            g.play(SND('int_click'), 0.25)
                        g.IF(g.expr('(q_r >= 10.0) && (q_nc < 8)', q_r=dr_r, q_nc=nc_), add_c)
                    g.IF(g.expr('!q_l', q_l=lmb_), end_drag)
                g.IF(g.get('BugDrag'), while_drag)
                # Right-click undoes last circle!
                def undo_c():
                    li_ = g.expr('q_nc - 1', q_nc=nc_)
                    g.call(KA + ':Array_Remove', TargetArray=g.get('BugCX'), IndexToRemove=li_)
                    g.call(KA + ':Array_Remove', TargetArray=g.get('BugCY'), IndexToRemove=li_)
                    g.call(KA + ':Array_Remove', TargetArray=g.get('BugCR'), IndexToRemove=li_)
                    g.play(SND('int_click'), 0.22)
                g.IF(g.expr('q_rmb && (q_nc > 0)', q_rmb=jp_d('RightMouseButton'), q_nc=nc_), undo_c)
                # Keyboard typing into BugNote!
                TYPE_KEYS = [(c, c) for c in 'ABCDEFGHIJKLMNOPQRSTUVWXYZ'] + [
                    ('Zero','0'),('One','1'),('Two','2'),('Three','3'),('Four','4'),
                    ('Five','5'),('Six','6'),('Seven','7'),('Eight','8'),('Nine','9'),
                    ('SpaceBar',' '),('Period','.'),('Comma',','),('Hyphen','-'),('Slash','/')
                ]
                for kn_, ch_ in TYPE_KEYS:
                    g.IF(jp_d(kn_), lambda ch_=ch_: g.IF(g.expr('q_ln < 105', q_ln=g.pure(KStr + ':Len', S=g.get('BugNote'))), lambda: g.set('BugNote', cat(g, g.get('BugNote'), ch_))))
                g.IF(jp_d('BackSpace'), lambda: g.IF(g.expr('q_ln > 0', q_ln=g.pure(KStr + ':Len', S=g.get('BugNote'))), lambda: g.set('BugNote', g.pure(KStr + ':GetSubstring', SourceString=g.get('BugNote'), StartIndex=0, Length=g.expr('q_ln - 1', q_ln=g.pure(KStr + ':Len', S=g.get('BugNote')))))))
                # Top banner (instruction + live diagnostic telemetry)
                g.call(HUDP + ':DrawRect', RectColor=g.pure(KM + ':MakeColor', R=0.14, G=0.02, B=0.03, A=0.88), ScreenX=g.expr('OX + 8.0*SX'), ScreenY=g.expr('OY + 6.0*SY'), ScreenW=g.expr('1008.0*SX'), ScreenH=g.expr('34.0*SY'))
                tx(g, 'BUG REPORTER [PAUSED]  -  DRAG LMB: CIRCLE AREA   RMB: UNDO CIRCLE   TYPE NOTE BELOW   ENTER: SAVE + SCREENSHOT   ESC: CANCEL', 16.0, 14.0, 992.0, 0.27, 1, (1.0, 0.90, 0.45, 1.0), 1.0)
                # Bottom note box + clickable CLEAR / SAVE REPORT / CANCEL buttons
                g.call(HUDP + ':DrawRect', RectColor=g.pure(KM + ':MakeColor', R=0.02, G=0.03, B=0.06, A=0.90), ScreenX=g.expr('OX + 8.0*SX'), ScreenY=g.expr('OY + 698.0*SY'), ScreenW=g.expr('1008.0*SX'), ScreenH=g.expr('64.0*SY'))
                tx(g, diag_s, 18.0, 703.0, 988.0, 0.24, 0, (0.65, 0.86, 0.98, 1.0), 1.0)
                # Input box
                g.call(HUDP + ':DrawRect', RectColor=g.pure(KM + ':MakeColor', R=0.06, G=0.09, B=0.14, A=0.96), ScreenX=g.expr('OX + 16.0*SX'), ScreenY=g.expr('OY + 722.0*SY'), ScreenW=g.expr('680.0*SX'), ScreenH=g.expr('32.0*SY'))
                cur_ch = g.pure(KM + ':SelectString', A='_', B=' ', bPickA=g.expr('sin(DevRNow * 6.0) > 0.0'))
                tx(g, cat(g, 'ISSUE: ', g.get('BugNote'), cur_ch), 24.0, 730.0, 664.0, 0.30, 1, (1.0, 1.0, 1.0, 1.0), 1.0)
                # Action buttons: CLEAR (706..788), SAVE+SHOT (796..918), CANCEL (926..1008)
                def bug_btn(bx, bw, label, col, fn_act):
                    hov_ = g.expr('(MX >= q_x) && (MX <= q_x + q_w) && (MY >= 722.0) && (MY <= 754.0)', q_x=bx, q_w=bw)
                    g.call(HUDP + ':DrawRect', RectColor=g.pure(KM + ':MakeColor', R=col[0], G=col[1], B=col[2], A=g.pure(KM + ':SelectFloat', A=1.0, B=0.82, bPickA=hov_)), ScreenX=g.expr('OX + q_x*SX', q_x=bx), ScreenY=g.expr('OY + 722.0*SY'), ScreenW=g.expr('q_w*SX', q_w=bw), ScreenH=g.expr('32.0*SY'))
                    tx(g, label, g.expr('q_x + 6.0', q_x=bx), 731.0, g.expr('q_w - 12.0', q_w=bw), 0.27, 1, (1.0, 1.0, 1.0, 1.0), 1.0)
                    g.IF(g.expr('Click && q_h', q_h=hov_), fn_act)
                def do_clr_c():
                    g.call(KA + ':Array_Clear', TargetArray=g.get('BugCX')); g.call(KA + ':Array_Clear', TargetArray=g.get('BugCY')); g.call(KA + ':Array_Clear', TargetArray=g.get('BugCR'))
                    g.play(SND('int_click'), 0.25)
                def do_cancel_bug():
                    g.set('BugMode', False)
                    g.IF(g.get('BugFromDev'), lambda: (g.oset(gm_, 'DevOn', True, GCP), set_dev_ui(True, g.oget(gm_, 'DevPaused', GCP))), lambda: set_dev_ui(False, False))
                    g.play(SND('int_click'), 0.25)
                bug_btn(706.0, 82.0, 'CLEAR', (0.35, 0.25, 0.12), do_clr_c)
                bug_btn(796.0, 122.0, 'SAVE + SHOT', (0.10, 0.52, 0.24), lambda: g.set('BugSnapF', 1))
                bug_btn(926.0, 82.0, 'CANCEL', (0.50, 0.14, 0.14), do_cancel_bug)
                g.IF(jp_d('Enter'), lambda: g.set('BugSnapF', 1))
                g.IF(jp_d('Escape'), do_cancel_bug)
            g.IF(g.expr('BugSnapF == 2'), do_snap_finish, lambda: g.IF(g.expr('BugSnapF == 1'), do_snap_capture, do_bug_edit))
        g.IF(g.get('BugMode'), bug_ui)
        # ====================================================================
        # PART 2: PAUSED 5-TAB DEV STUDIO PANEL (F8) + TOP-RIGHT TELEMETRY STRIP
        # ====================================================================
        def panel_open():
            # Escape or Xbox B closes Dev Studio cleanly
            g.IF(g.expr('e || b', e=jp_d('Escape'), b=jp_d('Gamepad_FaceButton_Right')), tog_dev)
            # Top-right live telemetry HUD box (X, Y, Z, Depth, Velocity, Sharks, Surface state)
            pw_t = g.pure(GS + ':GetPlayerPawn', PlayerIndex=0)
            g.call(GS + ':GetAllActorsOfClass', ActorClass=Sc.get_path_name()); sht_ = N(g, g.cur.get_owning_node())
            shn_ = g.pure(KA + ':Array_Length', TargetArray=sht_['OutActors'])
            pl_t = g.brk(g.pure('/Script/Engine.Actor:K2_GetActorLocation', self=pw_t))
            pr_t = g.pure(KM + ':BreakRotator', InRot=g.pure('/Script/Engine.Pawn:GetControlRotation', self=pw_t))
            spd_t = g.pure(KM + ':Round', A=g.pure(KM + ':VSize', A=g.pure('/Script/Engine.Actor:GetVelocity', self=pw_t)))
            dep_t = g.pure(KM + ':Round', A=g.oget(g.get('DiverRef'), 'DepthFt', DCP))
            g.call(HUDP + ':DrawRect', RectColor=g.pure(KM + ':MakeColor', R=0.01, G=0.03, B=0.06, A=0.80), ScreenX=g.expr('OX + 748.0*SX'), ScreenY=g.expr('OY + 14.0*SY'), ScreenW=g.expr('262.0*SX'), ScreenH=g.expr('102.0*SY'))
            tx(g, cat(g, 'TELEMETRY: ', g.oget(gm_, 'DevLvl', GCP)), 756.0, 20.0, 246.0, 0.25, 1, (1.0, 0.88, 0.28, 1.0), 1.0)
            tx(g, cat(g, 'POS: ', i2s(g, g.pure(KM + ':Round', A=pl_t['X'])), ', ', i2s(g, g.pure(KM + ':Round', A=pl_t['Y'])), ', ', i2s(g, g.pure(KM + ':Round', A=pl_t['Z']))), 756.0, 38.0, 246.0, 0.24, 0, (0.88, 0.96, 1.0, 1.0), 1.0)
            tx(g, cat(g, 'ROT YAW:', i2s(g, g.pure(KM + ':Round', A=pr_t['Yaw'])), '  PIT:', i2s(g, g.pure(KM + ':Round', A=pr_t['Pitch']))), 756.0, 56.0, 246.0, 0.24, 0, (0.82, 0.92, 0.98, 1.0), 1.0)
            tx(g, cat(g, 'DEPTH: ', i2s(g, dep_t), ' FT   SPD: ', i2s(g, spd_t), ' CM/S'), 756.0, 74.0, 246.0, 0.24, 0, (0.65, 0.95, 0.85, 1.0), 1.0)
            tx(g, cat(g, 'SHARKS: ', i2s(g, shn_), '   STATE: ', g.pure(KM + ':SelectString', A='SURFACE', B='UNDERWATER', bPickA=g.oget(g.get('DiverRef'), 'CamAbove', DCP))), 756.0, 92.0, 246.0, 0.24, 1, (1.0, 0.78, 0.40, 1.0), 1.0)

            # Main left Dev Studio Panel (x=14..462, y=14..550)
            g.call(HUDP + ':DrawRect', RectColor=g.pure(KM + ':MakeColor', R=0.01, G=0.025, B=0.05, A=0.84), ScreenX=g.expr('OX + 14.0*SX'), ScreenY=g.expr('OY + 14.0*SY'), ScreenW=g.expr('448.0*SX'), ScreenH=g.expr('536.0*SY'))
            g.call(HUDP + ':DrawRect', RectColor=g.pure(KM + ':MakeColor', R=0.05, G=0.14, B=0.22, A=0.94), ScreenX=g.expr('OX + 14.0*SX'), ScreenY=g.expr('OY + 14.0*SY'), ScreenW=g.expr('448.0*SX'), ScreenH=g.expr('30.0*SY'))
            tx(g, cat(g, 'DEVELOPER SETTINGS [F8]  ', g.oget(gm_, 'DevLvl', GCP)), 22.0, 21.0, 320.0, 0.28, 1, (1.0, 0.88, 0.25, 1.0), 1.0)
            # Top-right [PAUSED/LIVE] toggle button inside header (x=344..424, y=17..41)
            pv_ = g.oget(gm_, 'DevPaused', GCP)
            hp_ = g.expr('(MX >= 344.0) && (MX <= 424.0) && (MY >= 17.0) && (MY <= 41.0)')
            g.call(HUDP + ':DrawRect', RectColor=g.pure(KM + ':MakeColor', R=g.pure(KM + ':SelectFloat', A=0.62, B=0.12, bPickA=pv_), G=g.pure(KM + ':SelectFloat', A=0.24, B=0.48, bPickA=pv_), B=0.14, A=0.95), ScreenX=g.expr('OX + 344.0*SX'), ScreenY=g.expr('OY + 17.0*SY'), ScreenW=g.expr('80.0*SX'), ScreenH=g.expr('24.0*SY'))
            tx(g, g.pure(KM + ':SelectString', A='PAUSED', B='LIVE', bPickA=pv_), 348.0, 22.0, 72.0, 0.24, 1, (1.0, 1.0, 1.0, 1.0), 1.0)
            def tog_pause():
                g.oset(gm_, 'DevPaused', g.expr('!q_p', q_p=g.oget(gm_, 'DevPaused', GCP)), GCP)
                # IMPORTANT: read stored DevPaused AFTER oset (pure expr !DevPaused would re-evaluate inverted!)
                g.call(GS + ':SetGamePaused', bPaused=g.oget(gm_, 'DevPaused', GCP))
                g.play(SND('int_click'), 0.28)
            g.IF(g.expr('(Click && q_hp) || q_sp || q_ga', q_hp=hp_, q_sp=jp_d('SpaceBar'), q_ga=jp_d('Gamepad_FaceButton_Bottom')), tog_pause)
            # Close [X] button (x=428..456, y=17..41)
            hx_ = g.expr('(MX >= 428.0) && (MX <= 456.0) && (MY >= 17.0) && (MY <= 41.0)')
            g.call(HUDP + ':DrawRect', RectColor=g.pure(KM + ':MakeColor', R=0.55, G=0.12, B=0.12, A=0.92), ScreenX=g.expr('OX + 428.0*SX'), ScreenY=g.expr('OY + 17.0*SY'), ScreenW=g.expr('28.0*SX'), ScreenH=g.expr('24.0*SY'))
            tx(g, 'X', 435.0, 21.0, 16.0, 0.28, 1, (1.0, 1.0, 1.0, 1.0), 1.0)
            g.IF(g.expr('Click && q_hx', q_hx=hx_), tog_dev)

            # 6 Tab buttons (y=48..74): 0=ABOVE, 1=BELOW, 2=WORLD, 3=UW FX, 4=ABYSS, 5=TOOLS (+ Xbox LB/RB tab switch!)
            TAB_NAMES = ['1:ABOVE', '2:BELOW', '3:WORLD', '4:UW FX', '5:ABYSS', '6:TOOLS']
            g.IF(g.expr('t || rb', t=jp_d('Tab'), rb=jp_d('Gamepad_RightShoulder')), lambda: (g.oset(gm_, 'DevTab', g.pure(KM + ':Percent_IntInt', A=g.expr('q_tb + 1', q_tb=g.oget(gm_, 'DevTab', GCP)), B=6), GCP), g.oset(gm_, 'DevIdx', 0, GCP), g.set('DevDragI', -1), g.play(SND('int_click'), 0.22)))
            g.IF(jp_d('Gamepad_LeftShoulder'), lambda: (g.oset(gm_, 'DevTab', g.pure(KM + ':Percent_IntInt', A=g.expr('q_tb + 5', q_tb=g.oget(gm_, 'DevTab', GCP)), B=6), GCP), g.oset(gm_, 'DevIdx', 0, GCP), g.set('DevDragI', -1), g.play(SND('int_click'), 0.22)))
            for ti_, tlbl_ in enumerate(TAB_NAMES):
                tx0_ = 18.0 + ti_ * 73.5
                act_t = g.expr('q_tb == %d' % ti_, q_tb=g.oget(gm_, 'DevTab', GCP))
                hov_t = g.expr('(MX >= %s) && (MX <= %s) && (MY >= 48.0) && (MY <= 74.0)' % (tx0_, tx0_ + 70.0))
                ir_, ig_, ib_ = (0.16, 0.14, 0.07) if ti_ == 0 else ((0.06, 0.14, 0.22) if ti_ in (1, 2, 3) else ((0.08, 0.10, 0.24) if ti_ == 4 else (0.12, 0.12, 0.16)))
                g.call(HUDP + ':DrawRect', RectColor=g.pure(KM + ':MakeColor', R=g.pure(KM + ':SelectFloat', A=0.88, B=ir_, bPickA=act_t), G=g.pure(KM + ':SelectFloat', A=0.66, B=ig_, bPickA=act_t), B=g.pure(KM + ':SelectFloat', A=0.14, B=ib_, bPickA=act_t), A=0.95), ScreenX=g.expr('OX + %s*SX' % tx0_), ScreenY=g.expr('OY + 48.0*SY'), ScreenW=g.expr('70.0*SX'), ScreenH=g.expr('26.0*SY'))
                tx(g, tlbl_, tx0_ + 2.0, 54.0, 66.0, 0.21, 1, (1.0, 1.0, 1.0, 1.0), 0.9)
                g.IF(g.expr('(Click && q_ht) || q_tk', q_ht=hov_t, q_tk=jp_d(['One','Two','Three','Four','Five','Six'][ti_])),
                     lambda ti_=ti_: (g.oset(gm_, 'DevTab', ti_, GCP), g.oset(gm_, 'DevIdx', 0, GCP), g.set('DevDragI', -1), g.play(SND('int_click'), 0.22)))

            # Hotkeys F9/Y Save, BackSpace/X Reset always active in Dev Studio!
            g.IF(g.expr('k || y', k=jp_d('F9'), y=jp_d('Gamepad_FaceButton_Top')), lambda: (g.call(GCP + ':DevSave', self=gm_), g.play(SND('int_click'), 0.45)))
            g.IF(g.expr('k || x', k=jp_d('BackSpace'), x=jp_d('Gamepad_FaceButton_Left')), lambda: (g.call(GCP + ':DevReset', self=gm_), g.play(SND('int_click'), 0.40)))

            # ---- TABS 0..4: 8 SLIDERS ON TABS 0..3, 12 SLIDERS ON TAB 4 (5:ABYSS incl. FISH / WILDLIFE BRI)!
            def draw_sliders_tab():
                def sliders_ready():
                    tb_ = g.oget(gm_, 'DevTab', GCP)
                    base_ = g.expr('q_tb * 8', q_tb=tb_)
                    n_rows_ = g.pure(KM + ':SelectInt', A=12, B=8, bPickA=g.expr('q_tb == 4', q_tb=tb_))
                    r_step_ = g.pure(KM + ':SelectFloat', A=32.5, B=48.0, bPickA=g.expr('q_tb == 4', q_tb=tb_))
                    r_h_    = g.pure(KM + ':SelectFloat', A=29.0, B=40.0, bPickA=g.expr('q_tb == 4', q_tb=tb_))
                    r_y0_   = g.pure(KM + ':SelectFloat', A=80.0, B=86.0, bPickA=g.expr('q_tb == 4', q_tb=tb_))
                    lidx_ = g.oget(gm_, 'DevIdx', GCP)
                    g.IF(g.expr('u || gu', u=jp_d('Up'), gu=jp_d('Gamepad_DPad_Up')), lambda: (g.oset(gm_, 'DevIdx', g.pure(KM + ':Percent_IntInt', A=g.expr('q_i + q_nr - 1', q_i=lidx_, q_nr=n_rows_), B=n_rows_), GCP), g.play(SND('int_click'), 0.20)))
                    g.IF(g.expr('d || gd', d=jp_d('Down'), gd=jp_d('Gamepad_DPad_Down')), lambda: (g.oset(gm_, 'DevIdx', g.pure(KM + ':Percent_IntInt', A=g.expr('q_i + 1', q_i=lidx_), B=n_rows_), GCP), g.play(SND('int_click'), 0.20)))
                    dl_ = g.expr('a || b', a=dn_d('Left'), b=dn_d('Gamepad_DPad_Left'))
                    dr_ = g.expr('a || b', a=dn_d('Right'), b=dn_d('Gamepad_DPad_Right'))
                    jl_ = g.expr('a || b', a=jp_d('Left'), b=jp_d('Gamepad_DPad_Left'))
                    jr_ = g.expr('a || b', a=jp_d('Right'), b=jp_d('Gamepad_DPad_Right'))
                    shf_ = dn_d('LeftShift')
                    def adj_kb():
                        g.oset(gm_, 'DevNextStep', g.expr('DevRNow + 0.055'), GCP)
                        gi_ = g.expr('q_b + q_i', q_b=base_, q_i=g.oget(gm_, 'DevIdx', GCP))
                        cur_ = g.pure(KA + ':Array_Get', TargetArray=g.oget(gm_, 'DevVals', GCP), Index=gi_)['Item']
                        lo_  = g.pure(KA + ':Array_Get', TargetArray=g.oget(gm_, 'DevMin', GCP), Index=gi_)['Item']
                        hi_  = g.pure(KA + ':Array_Get', TargetArray=g.oget(gm_, 'DevMax', GCP), Index=gi_)['Item']
                        st_  = g.pure(KA + ':Array_Get', TargetArray=g.oget(gm_, 'DevStep', GCP), Index=gi_)['Item']
                        sgn_ = g.pure(KM + ':SelectFloat', A=1.0, B=-1.0, bPickA=dr_)
                        mul_ = g.pure(KM + ':SelectFloat', A=4.0, B=1.0, bPickA=shf_)
                        nv_ = g.pure(KM + ':FClamp', Value=g.expr('q_c + q_sg * q_st * q_m', q_c=cur_, q_sg=sgn_, q_st=st_, q_m=mul_), Min=lo_, Max=hi_)
                        g.call(KA + ':Array_Set', TargetArray=g.oget(gm_, 'DevVals', GCP), Index=gi_, Item=nv_, bSizeToFit=False)
                        g.call(GCP + ':DevApply', self=gm_)
                    g.IF(g.expr('(q_l || q_r) && (q_jl || q_jr || (DevRNow >= q_nt))', q_l=dl_, q_r=dr_, q_jl=jl_, q_jr=jr_, q_nt=g.oget(gm_, 'DevNextStep', GCP)), adj_kb)
                    # Active mouse drag update
                    lmb_s = dn_d('LeftMouseButton')
                    g.IF(g.expr('!q_lm', q_lm=lmb_s), lambda: g.set('DevDragI', -1))
                    def do_drag_s():
                        di_ = g.get('DevDragI')
                        lo_ = g.pure(KA + ':Array_Get', TargetArray=g.oget(gm_, 'DevMin', GCP), Index=di_)['Item']
                        hi_ = g.pure(KA + ':Array_Get', TargetArray=g.oget(gm_, 'DevMax', GCP), Index=di_)['Item']
                        pp_ = g.pure(KM + ':FClamp', Value=g.expr('(MX - 190.0) / 184.0'), Min=0.0, Max=1.0)
                        nv_ = g.expr('q_lo + q_p * (q_hi - q_lo)', q_lo=lo_, q_hi=hi_, q_p=pp_)
                        g.call(KA + ':Array_Set', TargetArray=g.oget(gm_, 'DevVals', GCP), Index=di_, Item=nv_, bSizeToFit=False)
                        g.call(GCP + ':DevApply', self=gm_)
                    g.IF(g.expr('(DevDragI >= 0) && q_lm', q_lm=lmb_s), do_drag_s)
                    # Draw rows cleanly (8 on tabs 0..3, 11 compact on tab 4 5:ABYSS!)
                    def draw_srow(row):
                        gi_ = g.expr('q_b + q_row', q_b=base_, q_row=row)
                        ry_ = g.expr('q_y0 + q_row * q_st', q_y0=r_y0_, q_row=row, q_st=r_step_)
                        sel_ = g.expr('q_row == q_ci', q_row=row, q_ci=g.oget(gm_, 'DevIdx', GCP))
                        in_bar_ = g.expr('(MX >= 186.0) && (MX <= 378.0) && (MY >= q_y - 2.0) && (MY <= q_y + q_h - 3.0)', q_y=ry_, q_h=r_h_)
                        in_row_ = g.expr('(MX >= 18.0) && (MX <= 456.0) && (MY >= q_y - 2.0) && (MY <= q_y + q_h - 1.0)', q_y=ry_, q_h=r_h_)
                        g.IF(g.expr('Click && q_ib', q_ib=in_bar_), lambda: (g.oset(gm_, 'DevIdx', row, GCP), g.set('DevDragI', gi_)))
                        g.IF(g.expr('Click && q_ir && !q_ib', q_ir=in_row_, q_ib=in_bar_), lambda: g.oset(gm_, 'DevIdx', row, GCP))
                        g.call(HUDP + ':DrawRect', RectColor=g.pure(KM + ':MakeColor', R=g.pure(KM + ':SelectFloat', A=0.95, B=0.04, bPickA=sel_), G=g.pure(KM + ':SelectFloat', A=0.75, B=0.08, bPickA=sel_), B=g.pure(KM + ':SelectFloat', A=0.15, B=0.14, bPickA=sel_), A=g.pure(KM + ':SelectFloat', A=0.24, B=0.55, bPickA=sel_)), ScreenX=g.expr('OX + 18.0*SX'), ScreenY=g.expr('OY + (q_y - 2.0)*SY', q_y=ry_), ScreenW=g.expr('440.0*SX'), ScreenH=g.expr('q_h*SY', q_h=r_h_))
                        nm_ = g.pure(KA + ':Array_Get', TargetArray=g.oget(gm_, 'DevNames', GCP), Index=gi_)['Item']
                        vl_ = g.pure(KA + ':Array_Get', TargetArray=g.oget(gm_, 'DevVals', GCP), Index=gi_)['Item']
                        lo_ = g.pure(KA + ':Array_Get', TargetArray=g.oget(gm_, 'DevMin', GCP), Index=gi_)['Item']
                        hi_ = g.pure(KA + ':Array_Get', TargetArray=g.oget(gm_, 'DevMax', GCP), Index=gi_)['Item']
                        pct_ = g.pure(KM + ':FClamp', Value=g.expr('(q_v - q_lo) / max(0.0001, q_hi - q_lo)', q_v=vl_, q_lo=lo_, q_hi=hi_), Min=0.0, Max=1.0)
                        vr_ = g.expr('q_r * 0.001', q_r=g.pure(KM + ':Round', A=g.expr('q_v * 1000.0', q_v=vl_)))
                        lbl_ = g.pure(KM + ':SelectString', A=cat(g, '> ', nm_), B=cat(g, '  ', nm_), bPickA=sel_)
                        ty_o_ = g.expr('q_y + q_h * 0.20', q_y=ry_, q_h=r_h_)
                        g.IF(sel_, lambda: tx(g, lbl_, 22.0, ty_o_, 166.0, 0.24, 1, (1.0, 0.90, 0.30, 1.0), 1.0),
                                   lambda: tx(g, lbl_, 22.0, ty_o_, 166.0, 0.24, 0, (0.86, 0.94, 1.0, 1.0), 1.0))
                        # Track + filled bar + bright thumb handle
                        by_o_ = g.expr('q_y + q_h * 0.24', q_y=ry_, q_h=r_h_)
                        g.call(HUDP + ':DrawRect', RectColor=g.pure(KM + ':MakeColor', R=0.05, G=0.09, B=0.15, A=0.96), ScreenX=g.expr('OX + 190.0*SX'), ScreenY=g.expr('OY + q_by*SY', q_by=by_o_), ScreenW=g.expr('184.0*SX'), ScreenH=g.expr('12.0*SY'))
                        g.call(HUDP + ':DrawRect', RectColor=g.pure(KM + ':MakeColor', R=g.pure(KM + ':SelectFloat', A=1.0, B=0.22, bPickA=sel_), G=g.pure(KM + ':SelectFloat', A=0.80, B=0.72, bPickA=sel_), B=g.pure(KM + ':SelectFloat', A=0.18, B=0.95, bPickA=sel_), A=0.96), ScreenX=g.expr('OX + 191.0*SX'), ScreenY=g.expr('OY + (q_by + 1.0)*SY', q_by=by_o_), ScreenW=g.expr('182.0*SX*q_p', q_p=pct_), ScreenH=g.expr('10.0*SY'))
                        g.call(HUDP + ':DrawRect', RectColor=g.pure(KM + ':MakeColor', R=1.0, G=1.0, B=1.0, A=1.0), ScreenX=g.expr('OX + (189.0 + 180.0 * q_p)*SX', q_p=pct_), ScreenY=g.expr('OY + (q_by - 3.0)*SY', q_by=by_o_), ScreenW=g.expr('5.0*SX'), ScreenH=g.expr('18.0*SY'))
                        tx(g, f2s(g, vr_), 382.0, ty_o_, 72.0, 0.26, 1, (1.0, 1.0, 1.0, 1.0), 1.0)
                    g.FOR(0, g.expr('q_nr - 1', q_nr=n_rows_), draw_srow)
                g.IF(g.oget(gm_, 'DevReady', GCP), sliders_ready, lambda: tx(g, 'DEV STUDIO: NO WATER MAT ON THIS MAP', 24.0, 96.0, 420.0, 0.30, 1, (1.0, 0.45, 0.35, 1.0), 1.0))

            # ---- TAB 5 (6:TOOLS): DIAGNOSTIC, PHOTO/SHARK SPAWNER & LIVE BRIGHTNESS TOOLS!
            def draw_tools_tab():
                def dev_sp_lbl():
                    cur_ = SP30_UI[0][1]
                    ds_ = g.oget(gm_, 'DevSpawnSp', GCP)
                    for idx_s, (_sk, sl_) in enumerate(SP30_UI[1:], 1):
                        cur_ = g.pure(KM + ':SelectString', A=sl_, B=cur_, bPickA=g.expr('q_sp == %d' % idx_s, q_sp=ds_))
                    return cat(g, 'SHARK: ', cur_)
                TOOLS_SPEC = [
                    (0,  'GOD MODE', lambda: g.pure(KM + ':SelectString', A='GOD MODE: ON', B='GOD MODE: OFF', bPickA=g.oget(gm_, 'DevGod', GCP)), lambda: g.oget(gm_, 'DevGod', GCP)),
                    (1,  'NOCLIP',   lambda: g.pure(KM + ':SelectString', A='NOCLIP: ON', B='NOCLIP: OFF', bPickA=g.oget(gm_, 'DevNoClip', GCP)), lambda: g.oget(gm_, 'DevNoClip', GCP)),
                    (2,  'SPEED',    lambda: g.pure(KM + ':SelectString', A='SWIM SPD: 1X', B=g.pure(KM + ':SelectString', A='SWIM SPD: 2.5X', B='SWIM SPD: 5X', bPickA=g.expr('q_sm == 1', q_sm=g.oget(gm_, 'DevSpdMode', GCP))), bPickA=g.expr('q_sm == 0', q_sm=g.oget(gm_, 'DevSpdMode', GCP))), lambda: g.expr('q_sm > 0', q_sm=g.oget(gm_, 'DevSpdMode', GCP))),
                    (3,  'FREEZE',   lambda: g.pure(KM + ':SelectString', A='FREEZE SHARKS: ON', B='FREEZE SHARKS: OFF', bPickA=g.oget(gm_, 'DevFreeze', GCP)), lambda: g.oget(gm_, 'DevFreeze', GCP)),
                    (10, 'SP_CYC',   dev_sp_lbl, lambda: True),
                    (11, 'SPAWN',    lambda: 'SPAWN SHARK HERE', lambda: True),
                    (12, 'TEETH',    lambda: g.pure(KM + ':SelectString', A='SHOW TEETH: ON', B='SHOW TEETH: OFF', bPickA=g.oget(gm_, 'DevTeeth', GCP)), lambda: g.oget(gm_, 'DevTeeth', GCP)),
                    (13, 'HIDEHUD',  lambda: g.pure(KM + ':SelectString', A='HIDE HUD: ON', B='HIDE HUD: OFF', bPickA=g.oget(gm_, 'DevHideHUD', GCP)), lambda: g.oget(gm_, 'DevHideHUD', GCP)),
                    (4,  'LIGHT',    lambda: 'TOGGLE FLASHLIGHT', lambda: g.oget(g.get('DiverRef'), 'LightOn', DCP)),
                    (5,  'VEG',      lambda: g.pure(KM + ':SelectString', A='CORAL/VEG: HIDDEN', B='CORAL/VEG: SHOWN', bPickA=g.oget(gm_, 'DevHideVeg', GCP)), lambda: g.oget(gm_, 'DevHideVeg', GCP)),
                    (6,  'BDR',      lambda: g.pure(KM + ':SelectString', A='BORDERS: HIDDEN', B='BORDERS: SHOWN', bPickA=g.oget(gm_, 'DevHideBdr', GCP)), lambda: g.oget(gm_, 'DevHideBdr', GCP)),
                    (7,  'SURF',     lambda: 'WARP TO SURFACE', lambda: False),
                    (8,  'BED',      lambda: 'WARP TO SEABED', lambda: False),
                    (9,  'CLEAR',    lambda: 'CLEAR ALL SHARKS', lambda: False),
                ]
                for slot_i, (aid_, _tag, lbl_fn, on_fn) in enumerate(TOOLS_SPEC):
                    col_i = slot_i % 2; row_i = slot_i // 2
                    bx_ = 20.0 + col_i * 220.0; by_ = 80.0 + row_i * 44.0
                    hov_ = g.expr('(MX >= %s) && (MX <= %s) && (MY >= %s) && (MY <= %s)' % (bx_, bx_ + 212.0, by_, by_ + 38.0))
                    is_on = on_fn()
                    if aid_ in (10, 11):
                        rc_ = g.pure(KM + ':MakeColor', R=0.14 if aid_ == 10 else 0.52, G=0.34 if aid_ == 10 else 0.36, B=0.52 if aid_ == 10 else 0.08, A=g.pure(KM + ':SelectFloat', A=1.0, B=0.88, bPickA=hov_))
                    else:
                        rc_ = g.pure(KM + ':MakeColor',
                            R=g.pure(KM + ':SelectFloat', A=0.14, B=0.07, bPickA=is_on),
                            G=g.pure(KM + ':SelectFloat', A=0.52, B=0.15, bPickA=is_on),
                            B=g.pure(KM + ':SelectFloat', A=0.26, B=0.24, bPickA=is_on),
                            A=g.pure(KM + ':SelectFloat', A=1.0, B=0.88, bPickA=hov_))
                    g.call(HUDP + ':DrawRect', RectColor=rc_, ScreenX=g.expr('OX + %s*SX' % bx_), ScreenY=g.expr('OY + %s*SY' % by_), ScreenW=g.expr('212.0*SX'), ScreenH=g.expr('38.0*SY'))
                    tx(g, lbl_fn(), bx_ + 8.0, by_ + 11.0, 196.0, 0.24, 1, (1.0, 1.0, 1.0, 1.0), 1.0)
                    g.IF(g.expr('Click && q_h', q_h=hov_), lambda aid_=aid_: (g.call(GCP + ':DevAction', self=gm_, Act=aid_), g.play(SND('int_click'), 0.30)))
                # Quick Above/Below Display Brightness sliders (moved here from Esc Pause menu!)
                def dev_bri_row(ry_, lbl_, var_name, drag_id):
                    lmb_sl = dn_d('LeftMouseButton')
                    in_m = g.expr('(MX >= 158.0) && (MX <= 182.0) && (MY >= q_y) && (MY <= q_y + 22.0)', q_y=ry_)
                    in_b = g.expr('(MX >= 186.0) && (MX <= 354.0) && (MY >= q_y) && (MY <= q_y + 22.0)', q_y=ry_)
                    in_p = g.expr('(MX >= 358.0) && (MX <= 382.0) && (MY >= q_y) && (MY <= q_y + 22.0)', q_y=ry_)
                    def step_v(d_):
                        nv_ = g.pure(KM + ':FClamp', Value=g.expr('q_r * 0.05', q_r=g.pure(KM + ':Round', A=g.expr('(q_v + q_d) * 20.0', q_v=g.get(var_name), q_d=d_))), Min=0.50, Max=2.00)
                        g.set(var_name, nv_); apply_bri_live(g); g.call(HCP + ':WriteSave'); g.play(SND('int_click'), 0.22)
                    def set_b():
                        pp_ = g.pure(KM + ':FClamp', Value=g.expr('(MX - 186.0) / 168.0'), Min=0.0, Max=1.0)
                        nv_ = g.pure(KM + ':FClamp', Value=g.expr('q_r * 0.01', q_r=g.pure(KM + ':Round', A=g.expr('(0.50 + q_p * 1.50) * 100.0', q_p=pp_))), Min=0.50, Max=2.00)
                        g.set(var_name, nv_); apply_bri_live(g)
                    g.IF(g.expr('Click && a', a=in_m), lambda: step_v(-0.05))
                    g.IF(g.expr('Click && a', a=in_p), lambda: step_v(0.05))
                    g.IF(g.expr('Click && a', a=in_b), lambda: (g.set('SetDragI', drag_id), set_b(), g.play(SND('int_click'), 0.20)))
                    g.IF(g.expr('(SetDragI == %d) && a' % drag_id, a=lmb_sl), set_b)
                    g.IF(g.expr('(SetDragI == %d) && !a' % drag_id, a=lmb_sl), lambda: (g.set('SetDragI', -1), g.call(HCP + ':WriteSave')))
                    tx(g, lbl_, 20.0, ry_ + 3.0, 134.0, 0.23, 1, (0.78, 0.92, 1.0, 1.0), 1.0)
                    g.call(HUDP + ':DrawRect', RectColor=g.pure(KM + ':MakeColor', R=0.08, G=0.18, B=0.28, A=0.95), ScreenX=g.expr('OX + 158.0*SX'), ScreenY=g.expr('OY + %s*SY' % ry_), ScreenW=g.expr('24.0*SX'), ScreenH=g.expr('20.0*SY'))
                    tx(g, '-', 158.0, ry_ + 1.0, 24.0, 0.30, 1, (1.0, 1.0, 1.0, 1.0), 1.0)
                    pct_ = g.pure(KM + ':FClamp', Value=g.expr('(q_v - 0.50) / 1.50', q_v=g.get(var_name)), Min=0.0, Max=1.0)
                    g.call(HUDP + ':DrawRect', RectColor=g.pure(KM + ':MakeColor', R=0.04, G=0.09, B=0.15, A=0.96), ScreenX=g.expr('OX + 186.0*SX'), ScreenY=g.expr('OY + %s*SY' % (ry_ + 4.0)), ScreenW=g.expr('168.0*SX'), ScreenH=g.expr('12.0*SY'))
                    g.call(HUDP + ':DrawRect', RectColor=g.pure(KM + ':MakeColor', R=0.20, G=0.78, B=0.96, A=0.96), ScreenX=g.expr('OX + 187.0*SX'), ScreenY=g.expr('OY + %s*SY' % (ry_ + 5.0)), ScreenW=g.expr('166.0*SX*q_p', q_p=pct_), ScreenH=g.expr('10.0*SY'))
                    g.call(HUDP + ':DrawRect', RectColor=g.pure(KM + ':MakeColor', R=0.08, G=0.18, B=0.28, A=0.95), ScreenX=g.expr('OX + 358.0*SX'), ScreenY=g.expr('OY + %s*SY' % ry_), ScreenW=g.expr('24.0*SX'), ScreenH=g.expr('20.0*SY'))
                    tx(g, '+', 358.0, ry_ + 1.0, 24.0, 0.30, 1, (1.0, 1.0, 1.0, 1.0), 1.0)
                    tx(g, cat(g, i2s(g, g.pure(KM + ':Round', A=g.expr('q_v * 100.0', q_v=g.get(var_name)))), '%'), 386.0, ry_ + 2.0, 68.0, 0.24, 1, (1.0, 1.0, 1.0, 1.0), 1.0)
                dev_bri_row(396.0, 'ABOVE/DISP BRI', 'GfxBright', 2)
                dev_bri_row(424.0, 'UNDERWATER BRI', 'GfxWaterBri', 3)
                tx(g, 'TIP: PRESS F3 ANYTIME FOR SCREENSHOTS - SPACE UNPAUSES', 22.0, 454.0, 430.0, 0.22, 0, (0.75, 0.90, 0.98, 1.0), 1.0)

            g.IF(g.expr('q_tb == 5', q_tb=g.oget(gm_, 'DevTab', GCP)), draw_tools_tab, draw_sliders_tab)

            # ---- PERSISTENT BOTTOM ACTION BAR ON ALL 6 TABS (y = 480..544)
            g.call(HUDP + ':DrawRect', RectColor=g.pure(KM + ':MakeColor', R=0.03, G=0.07, B=0.12, A=0.94), ScreenX=g.expr('OX + 14.0*SX'), ScreenY=g.expr('OY + 478.0*SY'), ScreenW=g.expr('448.0*SX'), ScreenH=g.expr('72.0*SY'))
            def bot_btn(bx, bw, label, col, fn_act):
                hov_ = g.expr('(MX >= %s) && (MX <= %s) && (MY >= 484.0) && (MY <= 516.0)' % (bx, bx + bw))
                g.call(HUDP + ':DrawRect', RectColor=g.pure(KM + ':MakeColor', R=col[0], G=col[1], B=col[2], A=g.pure(KM + ':SelectFloat', A=1.0, B=0.86, bPickA=hov_)), ScreenX=g.expr('OX + %s*SX' % bx), ScreenY=g.expr('OY + 484.0*SY'), ScreenW=g.expr('%s*SX' % bw), ScreenH=g.expr('32.0*SY'))
                tx(g, label, bx + 6.0, 493.0, bw - 12.0, 0.25, 1, (1.0, 1.0, 1.0, 1.0), 1.0)
                g.IF(g.expr('Click && q_h', q_h=hov_), fn_act)
            bot_btn(20.0, 134.0, 'SAVE PRESET [F9]', (0.10, 0.48, 0.24), lambda: (g.call(GCP + ':DevSave', self=gm_), g.play(SND('int_click'), 0.45)))
            # R31 (Bug 00304): 2-step Reset confirm visual (turns crimson CONFIRM RESET? while armed for 4s!)
            rst_arm31_ = g.expr('a && ((DevRNow - t) <= 4.0)', a=g.oget(gm_, 'DevRstConf31', GCP), t=g.oget(gm_, 'DevRstT031', GCP))
            g.IF(rst_arm31_,
                 lambda: bot_btn(162.0, 108.0, 'CONFIRM RESET?', (0.74, 0.14, 0.14), lambda: (g.call(GCP + ':DevReset', self=gm_), g.play(SND('int_click'), 0.45))),
                 lambda: bot_btn(162.0, 108.0, 'RESET [BKSP]', (0.42, 0.26, 0.10), lambda: (g.call(GCP + ':DevReset', self=gm_), g.play(SND('int_click'), 0.40))))
            bot_btn(278.0, 178.0, 'REPORT BUG + CIRCLE', (0.64, 0.14, 0.14), start_bug)
            tx(g, 'DRAG/ARROWS/D-PAD  -  TAB/1-6/LB-RB:TABS  -  SPACE/A:PAUSE  -  Y:SAVE  -  X:RST', 20.0, 526.0, 436.0, 0.21, 0, (0.72, 0.86, 0.96, 1.0), 0.9)
        g.IF(g.expr('q_on && !BugMode', q_on=g.oget(gm_, 'DevOn', GCP)), panel_open)
    g.IF(g.pure(KS + ':IsValid', Object=g.get('GM')), dev_body)
    # ---- ReceiveDrawHUD
    g = evg(Hbp); ev = g.event('ReceiveDrawHUD')
    g.set('VW', g.expr('x + 0.0', x=ev['SizeX'])); g.set('VH', g.expr('y + 0.0', y=ev['SizeY']))
    g.set('SX', g.expr('min(VW / 1024.0, VH / 768.0)')); g.set('SY', g.get('SX')); g.set('Now', g.now())
    g.set('OX', g.expr('(VW - 1024.0*SX) / 2.0')); g.set('OY', g.expr('(VH - 768.0*SY) / 2.0'))
    def uw60_():   # UW60+R34: Hor+ FOV — during live dive unlock PlayerCameraManager (`fov 0`) and drive DiverRef.BaseFov34 so RMB/LT aim zoom works seamlessly!
        g.set('FovAsp60', g.expr('VW / max(1.0, VH)'))
        hfov_ = hp60(g)
        pc0_ = g.pure(GS + ':GetPlayerController', PlayerIndex=0)
        def fov_dive34():
            g.oset(g.get('DiverRef'), 'BaseFov34', hfov_, DCP)
            g.set('FovSync34', True)
            g.call(KS + ':ExecuteConsoleCommand', Command='fov 0', SpecificPlayer=pc0_)
        def fov_menu34():
            g.call(KS + ':ExecuteConsoleCommand', Command=cat(g, 'fov ', f2s(g, hfov_)), SpecificPlayer=pc0_)
        dv_ok_ = g.expr('a && b', a=g.pure(KS + ':IsValid', Object=g.get('DiverRef')), b=g.pure(KS + ':IsValid', Object=g.get('GM')))
        g.IF(dv_ok_, lambda: g.IF(g.expr('m >= 1', m=g.oget(g.get('GM'), 'MatchState', GCP)), fov_dive34, fov_menu34), fov_menu34)
        g.call(KS + ':PrintString', InString=cat(g, '[gfx60] hor+ aspect=', f2s(g, g.get('FovAsp60')), ' base=', f2s(g, g.get('GfxFOV')), ' fov=', f2s(g, hfov_)), bPrintToScreen=False, bPrintToLog=True)
    need_fov34 = g.expr('(abs(VW / max(1.0, VH) - FovAsp60) > 0.005) || (!FovSync34 && v)', v=g.pure(KS + ':IsValid', Object=g.get('DiverRef')))
    g.IF(need_fov34, uw60_)
    pc = lambda: g.pure(GS + ':GetPlayerController', PlayerIndex=0)
    mp = g.call('/Script/Engine.PlayerController:GetMousePosition', self=pc())
    g.set('MX', g.expr('(x - OX) / SX', x=mp['LocationX'])); g.set('MY', g.expr('(y - OY) / SY', y=mp['LocationY']))
    def kd(k): return g.pure('/Script/Engine.PlayerController:IsInputKeyDown', self=pc(), Key=k)
    lm = kd('LeftMouseButton'); jp = g.pure('/Script/Engine.PlayerController:WasInputKeyJustPressed', self=pc(), Key='LeftMouseButton')
    g.set('Click', g.expr('(l && !LMBPrev) || j', l=lm, j=jp)); g.set('LMBPrev', kd('LeftMouseButton'))
    # R28 Native Xbox Controller Menu & Settings Navigation (strictly opt-in on real gamepad input; mouse/keyboard stays 100% untouched!)
    g.set('GPAdj28', 0); g.set('GPAFire28', False)
    g.IF(g.expr('(abs(MX - PrevMX27) > 3.0) || (abs(MY - PrevMY27) > 3.0) || l', l=lm), lambda: g.set('GPMode27', False))
    g.set('PrevMX27', g.get('MX')); g.set('PrevMY27', g.get('MY'))
    def gp_menu_nav27():
        gpa_h = lambda k_: g.pure('/Script/Engine.PlayerController:GetInputAnalogKeyState', self=pc(), Key=k_)
        dt_h = g.pure(GS + ':GetWorldDeltaSeconds')
        rt_h = g.pure(GS + ':GetRealTimeSeconds')
        hdt_ = g.pure(KM + ':SelectFloat', A=0.0167, B=g.pure(KM + ':FClamp', Value=dt_h, Min=0.004, Max=0.05), bPickA=g.expr('d < 0.001', d=dt_h))
        lx_h = gpa_h('Gamepad_LeftX'); ly_h = gpa_h('Gamepad_LeftY')
        sx_h = g.pure(KM + ':FClamp', Value=g.expr('a + b', a=lx_h, b=gpa_h('Gamepad_RightX')), Min=-1.0, Max=1.0)
        sy_h = g.pure(KM + ':FClamp', Value=g.expr('a + b', a=ly_h, b=gpa_h('Gamepad_RightY')), Min=-1.0, Max=1.0)
        dpu_h = kd('Gamepad_DPad_Up'); dpd_h = kd('Gamepad_DPad_Down'); dpl_h = kd('Gamepad_DPad_Left'); dpr_h = kd('Gamepad_DPad_Right')
        ga_h = kd('Gamepad_FaceButton_Bottom'); gb_h = kd('Gamepad_FaceButton_Right')
        gx_h = kd('Gamepad_FaceButton_Left'); gy_h = kd('Gamepad_FaceButton_Top')
        glb_h = kd('Gamepad_LeftShoulder'); grb_h = kd('Gamepad_RightShoulder')
        def gp_set_nav28():
            # Native Settings row-snapping & slider/option adjustment (zero pixel-hunting!)
            max_r = g.pure(KM + ':SelectInt', A=11, B=g.pure(KM + ':SelectInt', A=0, B=g.pure(KM + ':SelectInt', A=3, B=0, bPickA=g.expr('SetTab == 2')), bPickA=g.expr('SetTab == 1')), bPickA=g.expr('SetTab == 0'))
            up_v = g.expr('u || (ly > 0.48)', u=dpu_h, ly=ly_h)
            dn_v = g.expr('d || (ly < (0.0 - 0.48))', d=dpd_h, ly=ly_h)
            lf_v = g.expr('l || (lx < (0.0 - 0.48))', l=dpl_h, lx=lx_h)
            rt_v = g.expr('r || (lx > 0.48)', r=dpr_h, lx=lx_h)
            def step_up():
                g.set('GPMode27', True); g.set('DPNext27', g.expr('t + 0.17', t=rt_h))
                g.set('SetRow28', g.pure(KM + ':SelectInt', A=max_r, B=g.expr('SetRow28 - 1'), bPickA=g.expr('SetRow28 <= 0')))
                g.play(SND('int_click'), 0.16)
            def step_dn():
                g.set('GPMode27', True); g.set('DPNext27', g.expr('t + 0.17', t=rt_h))
                g.set('SetRow28', g.pure(KM + ':SelectInt', A=0, B=g.expr('SetRow28 + 1'), bPickA=g.expr('SetRow28 >= m', m=max_r)))
                g.play(SND('int_click'), 0.16)
            g.IF(g.expr('a && (t >= DPNext27)', a=up_v, t=rt_h), step_up)
            g.IF(g.expr('a && (t >= DPNext27)', a=dn_v, t=rt_h), step_dn)
            g.IF(g.expr('a && (t >= GPAdjNext28)', a=lf_v, t=rt_h), lambda: (g.set('GPMode27', True), g.set('GPAdjNext28', g.expr('t + 0.14', t=rt_h)), g.set('GPAdj28', -1)))
            g.IF(g.expr('a && (t >= GPAdjNext28)', a=rt_v, t=rt_h), lambda: (g.set('GPMode27', True), g.set('GPAdjNext28', g.expr('t + 0.14', t=rt_h)), g.set('GPAdj28', 1)))
            g.IF(g.expr('a && !GPAPrev27', a=ga_h), lambda: (g.set('GPMode27', True), g.set('GPAFire28', True)))
            g.IF(g.expr('x && !GPXPrev28 && !BindWait', x=gx_h), lambda: (g.set('GPMode27', True), g.call(HCP + ':ApplyGfx'), g.call(HCP + ':WriteSave'), g.play(SND('int_click'), 0.25), g.set('Screen', 0)))
            g.IF(g.expr('y && !GPYPrev28 && (SetTab == 0)', y=gy_h), lambda: (g.set('GPMode27', True), g.call(HCP + ':HandleBtn', Id=3)))
            g.IF(g.get('GPMode27'), lambda: (g.set('MX', -100.0), g.set('MY', -100.0)))
        def gp_shkcfg_nav31():
            # R31 Native Xbox Controller navigation inside CUSTOMIZE SHARKS modal (rows 0..11)
            up_s = g.expr('u || (ly > 0.48)', u=dpu_h, ly=ly_h)
            dn_s = g.expr('d || (ly < (0.0 - 0.48))', d=dpd_h, ly=ly_h)
            lf_s = g.expr('l || (lx < (0.0 - 0.48))', l=dpl_h, lx=lx_h)
            rt_s = g.expr('r || (lx > 0.48)', r=dpr_h, lx=lx_h)
            g.IF(g.expr('a && (t >= DPNext27)', a=up_s, t=rt_h), lambda: (g.set('GPMode27', True), g.set('DPNext27', g.expr('t + 0.16', t=rt_h)), g.set('ShkCfgRow31', g.pure(KM + ':SelectInt', A=11, B=g.expr('ShkCfgRow31 - 1'), bPickA=g.expr('ShkCfgRow31 <= 0'))), g.play(SND('int_click'), 0.16)))
            g.IF(g.expr('a && (t >= DPNext27)', a=dn_s, t=rt_h), lambda: (g.set('GPMode27', True), g.set('DPNext27', g.expr('t + 0.16', t=rt_h)), g.set('ShkCfgRow31', g.pure(KM + ':SelectInt', A=0, B=g.expr('ShkCfgRow31 + 1'), bPickA=g.expr('ShkCfgRow31 >= 11'))), g.play(SND('int_click'), 0.16)))
            g.IF(g.expr('a && (t >= GPAdjNext28)', a=lf_s, t=rt_h), lambda: (g.set('GPMode27', True), g.set('GPAdjNext28', g.expr('t + 0.15', t=rt_h)), g.IF(g.expr('ShkCfgRow31 == 11'), lambda: (g.set('ShkCfgFoot31', g.expr('1 - ShkCfgFoot31')), g.play(SND('int_click'), 0.16)), lambda: g.set('GPAdj28', -1))))
            g.IF(g.expr('a && (t >= GPAdjNext28)', a=rt_s, t=rt_h), lambda: (g.set('GPMode27', True), g.set('GPAdjNext28', g.expr('t + 0.15', t=rt_h)), g.IF(g.expr('ShkCfgRow31 == 11'), lambda: (g.set('ShkCfgFoot31', g.expr('1 - ShkCfgFoot31')), g.play(SND('int_click'), 0.16)), lambda: g.set('GPAdj28', 1))))
            g.IF(g.expr('a && !GPAPrev27', a=ga_h), lambda: (g.set('GPMode27', True), g.set('GPAFire28', True)))
            g.IF(g.get('GPMode27'), lambda: (g.set('MX', -100.0), g.set('MY', -100.0)))
        def gp_eq_nav31():
            # R31 Full Native Xbox Controller Navigation on Equipment Screen (Categories 0..3, 3x3 Item Grid + MORE, Enhanced Tools 0..2, BACK/DIVE!)
            g.IF(g.expr('GPPrevScr30 != 8'), lambda: (g.set('EqZone31', 1), g.set('EqCell31', 0), g.set('EqBot31', 1), g.set('GPPrevScr30', 8)))
            up_e = g.expr('u || (ly > 0.48)', u=dpu_h, ly=ly_h)
            dn_e = g.expr('d || (ly < (0.0 - 0.48))', d=dpd_h, ly=ly_h)
            lf_e = g.expr('l || (lx < (0.0 - 0.48))', l=dpl_h, lx=lx_h)
            rt_e = g.expr('r || (lx > 0.48)', r=dpr_h, lx=lx_h)
            has_tools_ = g.expr('(GameMode == 1) && (EqTab == 0)')
            has_more_ = g.expr('(GameMode == 1) && (p > 1)', p=aget(g, 'EqPages', g.get('EqTab')))
            def eq_has_slot(k_expr):
                return g.expr('s >= 0', s=aget(g, 'EqSlot', g.expr('b + k', b=g.expr('EqTab * 18 + EqPage * 9'), k=k_expr)))
            def eq_step_up():
                g.set('GPMode27', True); g.set('DPNext27', g.expr('t + 0.17', t=rt_h)); g.play(SND('int_click'), 0.16)
                def up_z1():
                    g.IF(g.expr('EqCell31 == 9'), lambda: g.set('EqCell31', 2),
                         lambda: g.IF(g.expr('EqCell31 < 3'), lambda: g.set('EqZone31', 0), lambda: g.set('EqCell31', g.expr('EqCell31 - 3'))))
                def up_z2():
                    g.set('EqZone31', 1)
                    c2_ = g.get('EqToolFoc31')
                    g.IF(eq_has_slot(g.expr('6 + c', c=c2_)), lambda: g.set('EqCell31', g.expr('6 + c', c=c2_)),
                         lambda: g.IF(eq_has_slot(g.expr('3 + c', c=c2_)), lambda: g.set('EqCell31', g.expr('3 + c', c=c2_)), lambda: g.set('EqCell31', c2_)))
                g.IF(g.expr('EqZone31 == 0'), lambda: g.set('EqZone31', 3),
                     lambda: g.IF(g.expr('EqZone31 == 1'), up_z1,
                                  lambda: g.IF(g.expr('EqZone31 == 2'), up_z2,
                                               lambda: g.IF(has_tools_, lambda: g.set('EqZone31', 2), lambda: (g.set('EqZone31', 1), g.set('EqCell31', 0))))))
            def eq_step_dn():
                g.set('GPMode27', True); g.set('DPNext27', g.expr('t + 0.17', t=rt_h)); g.play(SND('int_click'), 0.16)
                def dn_z1():
                    col1_ = g.pure(KM + ':Percent_IntInt', A=g.get('EqCell31'), B=3)
                    def to_below():
                        g.IF(has_tools_, lambda: (g.set('EqZone31', 2), g.set('EqToolFoc31', col1_)),
                             lambda: (g.set('EqZone31', 3), g.set('EqBot31', g.pure(KM + ':SelectInt', A=0, B=1, bPickA=g.expr('c == 0', c=col1_)))))
                    def chk_nxt():
                        nx_ = g.expr('EqCell31 + 3')
                        g.IF(eq_has_slot(nx_), lambda: g.set('EqCell31', nx_), to_below)
                    g.IF(g.expr('(EqCell31 == 9) || (EqCell31 >= 6)'), lambda: g.IF(g.expr('EqCell31 == 9'), lambda: (g.set('EqZone31', 3), g.set('EqBot31', 1)), to_below), chk_nxt)
                g.IF(g.expr('EqZone31 == 0'), lambda: (g.set('EqZone31', 1), g.set('EqCell31', 0)),
                     lambda: g.IF(g.expr('EqZone31 == 1'), dn_z1,
                                  lambda: g.IF(g.expr('EqZone31 == 2'), lambda: (g.set('EqZone31', 3), g.set('EqBot31', g.pure(KM + ':SelectInt', A=0, B=1, bPickA=g.expr('EqToolFoc31 == 0')))),
                                               lambda: g.set('EqZone31', 0))))
            def eq_step_lf():
                g.set('GPMode27', True); g.set('DPNext27', g.expr('t + 0.17', t=rt_h)); g.play(SND('int_click'), 0.16)
                def lf_z1():
                    def from_9():
                        g.IF(eq_has_slot(5), lambda: g.set('EqCell31', 5), lambda: g.IF(eq_has_slot(2), lambda: g.set('EqCell31', 2), lambda: g.set('EqCell31', 0)))
                    def in_grid_lf():
                        col_ = g.pure(KM + ':Percent_IntInt', A=g.get('EqCell31'), B=3)
                        row0_ = g.expr('EqCell31 - c', c=col_)
                        def wrap_r():
                            g.IF(eq_has_slot(g.expr('r + 2', r=row0_)), lambda: g.set('EqCell31', g.expr('r + 2', r=row0_)),
                                 lambda: g.IF(eq_has_slot(g.expr('r + 1', r=row0_)), lambda: g.set('EqCell31', g.expr('r + 1', r=row0_)), lambda: g.set('EqCell31', row0_)))
                        g.IF(g.expr('c > 0', c=col_), lambda: g.set('EqCell31', g.expr('EqCell31 - 1')), wrap_r)
                    g.IF(g.expr('EqCell31 == 9'), from_9, in_grid_lf)
                g.IF(g.expr('EqZone31 == 0'), lambda: (g.set('EqTab', g.pure(KM + ':Percent_IntInt', A=g.expr('EqTab + 3'), B=4)), g.set('EqPage', 0), g.set('EqCell31', 0)),
                     lambda: g.IF(g.expr('EqZone31 == 1'), lf_z1,
                                  lambda: g.IF(g.expr('EqZone31 == 2'), lambda: g.set('EqToolFoc31', g.pure(KM + ':Percent_IntInt', A=g.expr('EqToolFoc31 + 2'), B=3)),
                                               lambda: g.set('EqBot31', g.expr('1 - EqBot31')))))
            def eq_step_rt():
                g.set('GPMode27', True); g.set('DPNext27', g.expr('t + 0.17', t=rt_h)); g.play(SND('int_click'), 0.16)
                def rt_z1():
                    def in_grid_rt():
                        col_ = g.pure(KM + ':Percent_IntInt', A=g.get('EqCell31'), B=3)
                        row0_ = g.expr('EqCell31 - c', c=col_)
                        def try_next():
                            nx_ = g.expr('EqCell31 + 1')
                            g.IF(eq_has_slot(nx_), lambda: g.set('EqCell31', nx_), lambda: g.IF(has_more_, lambda: g.set('EqCell31', 9), lambda: g.set('EqCell31', row0_)))
                        g.IF(g.expr('c < 2', c=col_), try_next, lambda: g.IF(has_more_, lambda: g.set('EqCell31', 9), lambda: g.set('EqCell31', row0_)))
                    g.IF(g.expr('EqCell31 == 9'), lambda: g.IF(eq_has_slot(3), lambda: g.set('EqCell31', 3), lambda: g.set('EqCell31', 0)), in_grid_rt)
                g.IF(g.expr('EqZone31 == 0'), lambda: (g.set('EqTab', g.pure(KM + ':Percent_IntInt', A=g.expr('EqTab + 1'), B=4)), g.set('EqPage', 0), g.set('EqCell31', 0)),
                     lambda: g.IF(g.expr('EqZone31 == 1'), rt_z1,
                                  lambda: g.IF(g.expr('EqZone31 == 2'), lambda: g.set('EqToolFoc31', g.pure(KM + ':Percent_IntInt', A=g.expr('EqToolFoc31 + 1'), B=3)),
                                               lambda: g.set('EqBot31', g.expr('1 - EqBot31')))))
            g.IF(g.expr('a && (t >= DPNext27)', a=up_e, t=rt_h), eq_step_up)
            g.IF(g.expr('a && (t >= DPNext27)', a=dn_e, t=rt_h), eq_step_dn)
            g.IF(g.expr('a && (t >= DPNext27)', a=lf_e, t=rt_h), eq_step_lf)
            g.IF(g.expr('a && (t >= DPNext27)', a=rt_e, t=rt_h), eq_step_rt)
            def eq_press_a():
                g.set('GPMode27', True)
                def a_z0():
                    g.IF(g.expr('(GameMode == 0) && (p > 1)', p=aget(g, 'EqPages', g.get('EqTab'))),
                         lambda: (g.set('EqPage', g.pure(KM + ':Percent_IntInt', A=g.expr('EqPage + 1'), B=g.pure(KM + ':Max', A=1, B=aget(g, 'EqPages', g.get('EqTab'))))), g.set('EqCell31', 0), g.play(SND('int_click'), 0.22)),
                         lambda: (g.set('EqZone31', 1), g.set('EqCell31', 0), g.play(SND('int_click'), 0.18)))
                g.IF(g.expr('EqZone31 == 0'), a_z0,
                     lambda: g.IF(g.expr('EqZone31 == 3'), lambda: g.call(HCP + ':HandleBtn', Id=g.pure(KM + ':SelectInt', A=1, B=2, bPickA=g.expr('EqBot31 == 0'))),
                                  lambda: g.set('GPAFire28', True)))
            g.IF(g.expr('a && !GPAPrev27', a=ga_h), eq_press_a)
            g.IF(g.expr('x && !GPXPrev28', x=gx_h), lambda: (g.set('GPMode27', True), g.call(HCP + ':HandleBtn', Id=2)))
            def sync_eq_cur():
                g.IF(g.expr('EqZone31 == 3'),
                     lambda: (g.set('MX', g.pure(KM + ':SelectFloat', A=310.0, B=714.0, bPickA=g.expr('EqBot31 == 0'))), g.set('MY', 736.0)),
                     lambda: (g.set('MX', -100.0), g.set('MY', -100.0)))
            g.IF(g.get('GPMode27'), sync_eq_cur)
        def gp_cur_nav28():
            # R30..R34 Pure Native Button-Snapping Navigation (skips hidden Debrief/Career/Sharkopedia buttons & defaults Career to MISSIONS!)
            nb_h = g.pure(KA + ':Array_Length', TargetArray=g.get('BtnScreen'))
            ok_g34 = g.oget(g.get('GM'), 'Success', GCP)
            def nav_btn_hid34(bi_i):
                bid_g = aget(g, 'BtnId', bi_i)
                h_12a = g.expr('(id == 2) || ((id == 3) && ok) || ((id == 10) && !DebriefCS)', id=bid_g, ok=ok_g34)
                h_12b = g.expr('((id == 9) && ok && !DebriefCS) || ((id == 11) && !(ok && !DebriefCS))', id=bid_g, ok=ok_g34)
                h_12 = g.expr('(Screen == 12) && (a || b)', a=h_12a, b=h_12b)
                h_ot = g.expr('((Screen == 2) && (id == 3)) || ((Screen == 7) && (id == 8))', id=bid_g)
                return g.expr('a || b', a=h_12, b=h_ot)
            def snap_first30():
                g.set('BestBtnOk27', False); g.set('BestBtnD27', 999999.0)
                def scan_first30(bi_i):
                    def chk_f():
                        a1_ = g.brk(aget(g, 'BtnArea', bi_i)); a2_ = g.brk(aget(g, 'BtnArea2', bi_i))
                        cx_ = g.expr('(a + b) * 0.5', a=a1_['X'], b=a2_['X']); cy_ = g.expr('(a + b) * 0.5', a=a1_['Y'], b=a2_['Y'])
                        is_cm_ = g.expr('(Screen == 2) && (id == 2)', id=aget(g, 'BtnId', bi_i))
                        sc_ = g.pure(KM + ':SelectFloat', A=-1000.0, B=g.expr('y * 100.0 + x', y=cy_, x=cx_), bPickA=is_cm_)
                        g.IF(g.expr('s < BestBtnD27', s=sc_), lambda: (g.set('BestBtnD27', sc_), g.set('BestBtnX27', cx_), g.set('BestBtnY27', cy_), g.set('BestBtnOk27', True)))
                    g.IF(g.expr('(s == Screen) && !hd', s=aget(g, 'BtnScreen', bi_i), hd=nav_btn_hid34(bi_i)), chk_f)
                g.FOR(0, g.expr('n - 1', n=nb_h), scan_first30)
                g.IF(g.get('BestBtnOk27'), lambda: (g.set('GPMX27', g.get('BestBtnX27')), g.set('GPMY27', g.get('BestBtnY27'))))
                g.set('GPPrevScr30', g.get('Screen'))
            up_n = g.expr('u || (ly > 0.48)', u=dpu_h, ly=ly_h)
            dn_n = g.expr('d || (ly < (0.0 - 0.48))', d=dpd_h, ly=ly_h)
            lf_n = g.expr('l || (lx < (0.0 - 0.48))', l=dpl_h, lx=lx_h)
            rt_n = g.expr('r || (lx > 0.48)', r=dpr_h, lx=lx_h)
            dp_any = g.expr('u || d || l || r', u=up_n, d=dn_n, l=lf_n, r=rt_n)
            g.IF(g.expr('GPMode27 && (GPPrevScr30 != Screen)'), snap_first30)
            def do_dpad_snap():
                g.IF(g.expr('!GPMode27'), lambda: (g.set('GPMode27', True), snap_first30()))
                g.set('GPMode27', True); g.set('DPNext27', g.expr('t + 0.18', t=rt_h))
                dx_h = g.expr('a - b', a=b2f(g, rt_n), b=b2f(g, lf_n))
                dy_h = g.expr('a - b', a=b2f(g, dn_n), b=b2f(g, up_n))
                g.set('BestBtnD27', 999999.0); g.set('BestBtnOk27', False)
                def try_cand27(cx_, cy_):
                    vx_ = g.expr('c - GPMX27', c=cx_); vy_ = g.expr('c - GPMY27', c=cy_)
                    proj_ = g.expr('vx * dx + vy * dy', vx=vx_, vy=vy_, dx=dx_h, dy=dy_h)
                    perp_ = g.expr('abs(vx * dy - vy * dx)', vx=vx_, vy=vy_, dx=dx_h, dy=dy_h)
                    sc_ = g.expr('p + q * 2.2', p=proj_, q=perp_)
                    g.IF(g.expr('(p > 12.0) && (s < BestBtnD27)', p=proj_, s=sc_), lambda: (g.set('BestBtnD27', sc_), g.set('BestBtnX27', cx_), g.set('BestBtnY27', cy_), g.set('BestBtnOk27', True)))
                def scan_btn27(bi_i):
                    def chk_b():
                        a1_ = g.brk(aget(g, 'BtnArea', bi_i)); a2_ = g.brk(aget(g, 'BtnArea2', bi_i))
                        try_cand27(g.expr('(a + b) * 0.5', a=a1_['X'], b=a2_['X']), g.expr('(a + b) * 0.5', a=a1_['Y'], b=a2_['Y']))
                    g.IF(g.expr('(s == Screen) && !hd', s=aget(g, 'BtnScreen', bi_i), hd=nav_btn_hid34(bi_i)), chk_b)
                g.FOR(0, g.expr('n - 1', n=nb_h), scan_btn27)
                # R31+R33: Include CUSTOMIZE SHARKS button (512, 676) in D-Pad/Stick snap on Random Mission (Screen == 1)!
                g.IF(g.expr('Screen == 1'), lambda: try_cand27(512.0, 676.0))
                g.IF(g.get('BestBtnOk27'),
                     lambda: (g.set('GPMX27', g.get('BestBtnX27')), g.set('GPMY27', g.get('BestBtnY27')), g.play(SND('int_click'), 0.18)))
            g.IF(g.expr('a && (t >= DPNext27)', a=dp_any, t=rt_h), do_dpad_snap)
            g.IF(g.expr('a && !GPAPrev27', a=ga_h), lambda: (g.IF(g.expr('!GPMode27'), lambda: (g.set('GPMode27', True), snap_first30()), lambda: g.set('Click', True))))
            # R31 shortcuts: Y on Screen 1 opens CUSTOMIZE SHARKS; X on Screen 3 cycles Career Difficulty!
            g.IF(g.expr('y && !GPYPrev28 && (Screen == 1)', y=gy_h), lambda: (g.set('GPMode27', True), g.set('ShkCfgOpen31', True), g.set('ShkCfgRow31', 0), g.play(SND('int_click'), 0.22)))
            def cyc_car_diff31():
                nd31_ = g.pure(KM + ':Percent_IntInt', A=g.expr('a + 1', a=g.pure(KM + ':Round', A=g.oget(g.get('GM'), 'Difficulty', GCP))), B=3)
                g.oset(g.get('GM'), 'Difficulty', g.expr('a + 0.0', a=nd31_), GCP); g.set('DiffSav31', g.expr('a + 1', a=nd31_)); g.call(HCP + ':WriteSave'); g.play(SND('int_click'), 0.22)
            g.IF(g.expr('x && !GPXPrev28 && (Screen == 3)', x=gx_h), lambda: (g.set('GPMode27', True), cyc_car_diff31()))
            g.IF(g.get('GPMode27'), lambda: (g.set('MX', g.get('GPMX27')), g.set('MY', g.get('GPMY27'))))
        def gp_pause_nav34():
            # Clean Xbox Pause Menu Navigation (YES / NO only)
            lf_p = g.expr('l || (lx < (0.0 - 0.48))', l=dpl_h, lx=lx_h)
            rt_p = g.expr('r || (lx > 0.48)', r=dpr_h, lx=lx_h)
            g.IF(g.expr('a && (t >= GPAdjNext28)', a=lf_p, t=rt_h), lambda: (g.set('GPMode27', True), g.set('GPAdjNext28', g.expr('t + 0.15', t=rt_h)), g.set('PauseCol34', g.expr('1 - PauseCol34')), g.play(SND('int_click'), 0.16)))
            g.IF(g.expr('a && (t >= GPAdjNext28)', a=rt_p, t=rt_h), lambda: (g.set('GPMode27', True), g.set('GPAdjNext28', g.expr('t + 0.15', t=rt_h)), g.set('PauseCol34', g.expr('1 - PauseCol34')), g.play(SND('int_click'), 0.16)))
            g.IF(g.expr('a && !GPAPrev27', a=ga_h), lambda: (g.set('GPMode27', True), g.call(HCP + ':HandleBtn', Id=g.pure(KM + ':SelectInt', A=2, B=3, bPickA=g.expr('PauseCol34 == 0')))))
            def sync_p_cur34():
                nb_p = g.pure(KA + ':Array_Length', TargetArray=g.get('BtnScreen'))
                want_id = g.pure(KM + ':SelectInt', A=2, B=3, bPickA=g.expr('PauseCol34 == 0'))
                def scan_p(bi_i):
                    def set_p():
                        a1_ = g.brk(aget(g, 'BtnArea', bi_i)); a2_ = g.brk(aget(g, 'BtnArea2', bi_i))
                        g.set('MX', g.expr('(a + b) * 0.5', a=a1_['X'], b=a2_['X'])); g.set('MY', g.expr('(a + b) * 0.5', a=a1_['Y'], b=a2_['Y']))
                    g.IF(g.expr('(s == 10) && (id == w)', s=aget(g, 'BtnScreen', bi_i), id=aget(g, 'BtnId', bi_i), w=want_id), set_p)
                g.FOR(0, g.expr('n - 1', n=nb_p), scan_p)
            g.IF(g.get('GPMode27'), sync_p_cur34)
        g.IF(g.expr('Screen == 4'), gp_set_nav28,
             lambda: g.IF(g.expr('Screen == 8'), gp_eq_nav31,
                          lambda: g.IF(g.expr('(Screen == 1) && ShkCfgOpen31'), gp_shkcfg_nav31,
                                       lambda: g.IF(g.expr('Screen == 10'), gp_pause_nav34, gp_cur_nav28))))
        def gp_back27():
            g.set('GPMode27', True); g.play(SND('int_click'), 0.25)
            g.IF(g.expr('(Screen == 1) && ShkCfgOpen31'), lambda: (g.set('ShkCfgOpen31', False), g.call(HCP + ':WriteSave')),
                 lambda: g.IF(g.expr('(Screen == 10) || (Screen == 11)'), lambda: g.call(HCP + ':Resume'),
                              lambda: g.IF(g.expr('Screen == 8'), lambda: g.IF(g.expr('CarSel >= 0'), lambda: g.set('Screen', 3), lambda: g.set('Screen', 1)),
                                           lambda: g.IF(g.expr('Screen == 3'), lambda: g.set('Screen', 2),
                                                        lambda: g.IF(g.expr('Screen == 12'), lambda: (g.call(GS + ':SetGamePaused', bPaused=False), g.call(GS + ':OpenLevel', LevelName='/Game/Shark/Maps/L_MainMenu', bAbsolute=True, Options='')),
                                                                     lambda: g.IF(g.expr('(Screen > 0) && !BindWait'), lambda: g.set('Screen', 0)))))))
        g.IF(g.expr('b && !GPBPrev27', b=gb_h), gp_back27)
        def gp_tab_prev28():
            g.set('GPMode27', True); g.play(SND('int_click'), 0.22)
            g.IF(g.expr('Screen == 8'), lambda: (g.set('EqTab', g.pure(KM + ':Percent_IntInt', A=g.expr('EqTab + 3'), B=4)), g.set('EqPage', 0), g.set('EqZone31', 1), g.set('EqCell31', 0)))
            g.IF(g.expr('Screen == 4'), lambda: (g.set('SetTab', g.pure(KM + ':Percent_IntInt', A=g.expr('SetTab + 3'), B=4)), g.set('SetRow28', 0)))
            g.IF(g.expr('(Screen == 1) && !ShkCfgOpen31'), lambda: g.set('MapIdx', g.pure(KM + ':Percent_IntInt', A=g.expr('MapIdx + n - 1', n=g.pure(KA + ':Array_Length', TargetArray=g.get('MapLevels'))), B=g.pure(KA + ':Array_Length', TargetArray=g.get('MapLevels')))))
            g.IF(g.expr('Screen == 3'), lambda: g.set('CarPick', g.pure(KM + ':Max', A=0, B=g.expr('CarPick - 1'))))
            g.IF(g.expr('Screen == 7'), lambda: g.set('PaIdx', g.pure(KM + ':Percent_IntInt', A=g.expr('PaIdx + n - 1', n=g.pure(KA + ':Array_Length', TargetArray=g.get('PaName'))), B=g.pure(KA + ':Array_Length', TargetArray=g.get('PaName')))))
        def gp_tab_next28():
            g.set('GPMode27', True); g.play(SND('int_click'), 0.22)
            g.IF(g.expr('Screen == 8'), lambda: (g.set('EqTab', g.pure(KM + ':Percent_IntInt', A=g.expr('EqTab + 1'), B=4)), g.set('EqPage', 0), g.set('EqZone31', 1), g.set('EqCell31', 0)))
            g.IF(g.expr('Screen == 4'), lambda: (g.set('SetTab', g.pure(KM + ':Percent_IntInt', A=g.expr('SetTab + 1'), B=4)), g.set('SetRow28', 0)))
            g.IF(g.expr('(Screen == 1) && !ShkCfgOpen31'), lambda: g.set('MapIdx', g.pure(KM + ':Percent_IntInt', A=g.expr('MapIdx + 1'), B=g.pure(KA + ':Array_Length', TargetArray=g.get('MapLevels')))))
            g.IF(g.expr('Screen == 3'), lambda: g.set('CarPick', g.pure(KM + ':Min', A=g.expr('CarPick + 1'), B=g.pure(KM + ':Min', A=g.get('CarLvl'), B=7))))
            g.IF(g.expr('Screen == 7'), lambda: g.set('PaIdx', g.pure(KM + ':Percent_IntInt', A=g.expr('PaIdx + 1'), B=g.pure(KA + ':Array_Length', TargetArray=g.get('PaName')))))
        g.IF(g.expr('l && !GPLBPrev27', l=glb_h), gp_tab_prev28)
        g.IF(g.expr('r && !GPRBPrev27', r=grb_h), gp_tab_next28)
        g.set('GPAPrev27', ga_h); g.set('GPBPrev27', gb_h); g.set('GPXPrev28', gx_h); g.set('GPYPrev28', gy_h)
        g.set('GPLBPrev27', glb_h); g.set('GPRBPrev27', grb_h)
    def gp_ingame_detect30():
        gpa_i = lambda k_: g.pure('/Script/Engine.PlayerController:GetInputAnalogKeyState', self=pc(), Key=k_)
        ga1_ = g.expr('(abs(lx) > 0.25) || (abs(ly) > 0.25) || (abs(rx) > 0.25) || (abs(ry) > 0.25)',
                      lx=gpa_i('Gamepad_LeftX'), ly=gpa_i('Gamepad_LeftY'), rx=gpa_i('Gamepad_RightX'), ry=gpa_i('Gamepad_RightY'))
        ga2_ = g.expr('(rt > 0.25) || (lt > 0.25) || a || b',
                      rt=gpa_i('Gamepad_RightTriggerAxis'), lt=gpa_i('Gamepad_LeftTriggerAxis'),
                      a=kd('Gamepad_FaceButton_Bottom'), b=kd('Gamepad_FaceButton_Right'))
        ga3_ = g.expr('x || y || lb || rb',
                      x=kd('Gamepad_FaceButton_Left'), y=kd('Gamepad_FaceButton_Top'),
                      lb=kd('Gamepad_LeftShoulder'), rb=kd('Gamepad_RightShoulder'))
        ga4_ = g.expr('rs || dpl || dpr',
                      rs=kd('Gamepad_RightThumbstick'), dpl=kd('Gamepad_DPad_Left'), dpr=kd('Gamepad_DPad_Right'))
        gp_act_ = g.expr('a || b || c || d', a=ga1_, b=ga2_, c=ga3_, d=ga4_)
        kb1_ = g.expr('w || s || a || d', w=kd('W'), s=kd('S'), a=kd('A'), d=kd('D'))
        kb2_ = g.expr('f || b || r || sp', f=kd('F'), b=kd('B'), r=kd('R'), sp=kd('SpaceBar'))
        kb_act_ = g.expr('a || b', a=kb1_, b=kb2_)
        g.IF(gp_act_, lambda: g.set('GPMode27', True), lambda: g.IF(kb_act_, lambda: g.set('GPMode27', False)))
    g.IF(g.expr('(Screen >= 0) && !BugMode'), gp_menu_nav27, gp_ingame_detect30)
    def simc():
        g.set('MX', g.get('SimMX')); g.set('MY', g.get('SimMY')); g.set('Click', True); g.set('SimClick', False)
        g.call(KS + ':PrintString', InString=g.pure(KStr + ':Concat_StrStr', A='[simclick] screen ', B=g.pure(KStr + ':Conv_IntToString', InInt=g.get('Screen'))), bPrintToScreen=False, bPrintToLog=True)
    g.IF(g.get('SimClick'), simc)
    g.IF(g.get('SimHover'), lambda: (g.set('MX', g.get('SimMX')), g.set('MY', g.get('SimMY'))))   # ENH19b QA hover hook
    g.IF(g.expr('!v', v=g.pure(KS + ':IsValid', Object=g.get('GM'))), lambda: g.set('GM', g.castout(g.cast(g.pure(GS + ':GetGameMode'), GMc))))
    def once_():
        g.set('SavLoaded', True); g.call(HCP + ':LoadSave'); g.set('LoadT0', g.get('Now'))
        pv_ = g.call(KS + ':ParseParamValue', InString=g.call(KS + ':GetCommandLine')['ReturnValue'], InParam='SharkCareerSlot=')   # C1 career: QA launches pass -SharkCareerSlot=<test slot>
        g.IF(pv_['ReturnValue'], lambda: g.set('CarSlot', pv_['OutValue']))
        g.call(HCP + ':LoadCareer')
        g.call(HCP + ':LoadControls')   # S25 F
        g.set('LoadTI', g.pure(KA + ':Array_Find', TargetArray=g.get('MapLevels'), ItemToFind=g.pure(KStr + ':Concat_StrStr', A='/Game/Shark/Maps/', B=g.call(GS + ':GetCurrentLevelName', bRemovePrefixString=True)['ReturnValue']))); g.call(HCP + ':ApplyVeg'); g.call(HCP + ':ApplyAssets'); g.call(HCP + ':ApplyFish')   # fix37 veg + fix40 assets + fix45 fish
        cl_ = g.call(KS + ':GetCommandLine')['ReturnValue']
        off_ = g.pure(KS + ':ParseParam', InString=cl_, InParam='RenderOffscreen')
        g.IF(g.expr('f && !o', f=g.get('SavFound'), o=off_), lambda: g.call(HCP + ':ApplyGfx'), lambda: g.call(HCP + ':ApplyRTX'))
    g.IF(g.expr('!SavLoaded'), once_)
    def fetch():
        g.set('GM', g.pure(GS + ':GetGameMode'), )
    def cnx_():   # SUCC19: L_MainMenu opened by the debrief NEXT button -> career mission screen at the next mission (RecordHunt already raised CarLvl)
        g.set('CarNextChk', True)
        gmb_ = g.pure(GS + ':GetGameMode')
        def go_():
            g.set('CarPick', g.pure(KM + ':Min', A=g.get('CarLvl'), B=7)); g.set('Screen', 3)
            g.call(KS + ':PrintString', InString=cat(g, '[succ] carnext pick ', i2s(g, g.get('CarPick'))), bPrintToScreen=False, bPrintToLog=True)
        g.IF(g.pure(GS + ':HasOption', Options=g.oget(gmb_, 'OptionsString', '/Script/Engine.GameModeBase'), InKey='carnext'), go_)
    g.IF(g.expr('!CarNextChk && SavLoaded && v', v=g.pure(KS + ':IsValid', Object=g.pure(GS + ':GetGameMode'))), cnx_)
    g.IF(g.expr('!v', v=g.pure(KS + ':IsValid', Object=g.get('DiverRef'))), lambda: g.set('DiverRef', g.castout(g.cast(g.pure(GS + ':GetPlayerPawn', PlayerIndex=0), Dc))))
    g.IF(g.expr('!LookSync28 && SavLoaded && v', v=g.pure(KS + ':IsValid', Object=g.get('DiverRef'))), lambda: apply_look_live28(g))
    ms = lambda: g.oget(g.get('GM'), 'MatchState', GCP)
    esc = g.expr('k || st', k=kd('Escape'), st=kd('Gamepad_Special_Right')); pk = kd('P')   # R27: Xbox Start toggles Pause!
    def escp():
        g.IF(g.expr('(m == 2) && (Screen < 0) && !dy', m=ms(), dy=g.oget(g.get('GM'), 'Dying', GCP)), lambda: g.call(HCP + ':PauseTo', Scr=10),
             lambda: g.IF(g.expr('(Screen == 10) || (Screen == 11)'), lambda: g.call(HCP + ':Resume'),
                          lambda: g.IF(g.expr('Screen == 12'), lambda: (g.call(GS + ':SetGamePaused', bPaused=False), g.call(GS + ':OpenLevel', LevelName='/Game/Shark/Maps/L_MainMenu', bAbsolute=True, Options='')))))
    g.IF(g.expr('e && !EscPrev && !BugMode && !q_dv', e=esc, q_dv=g.oget(g.get('GM'), 'DevOn', GCP)), escp); g.set('EscPrev', esc)
    def pp():
        g.IF(g.expr('(m == 2) && (Screen < 0) && !dy', m=ms(), dy=g.oget(g.get('GM'), 'Dying', GCP)), lambda: g.call(HCP + ':PauseTo', Scr=11),
             lambda: g.IF(g.expr('Screen == 11'), lambda: g.call(HCP + ':Resume')))
    g.IF(g.expr('p && !PPrev && !BugMode && !q_dv', p=pk, q_dv=g.oget(g.get('GM'), 'DevOn', GCP)), pp); g.set('PPrev', kd('P'))
    g.IF(g.expr('(Screen == 11) && Click'), lambda: g.call(HCP + ':Resume'))
    g.IF(g.expr('(m == 2) && (Screen == 0)', m=ms()), lambda: g.set('Screen', -1))
    def toDebrief():
        succ = g.oget(g.get('GM'), 'Success', GCP)
        head = g.pure(KM + ':SelectString', A='You have done it !', B='You died !', bPickA=succ)
        allt = cat(g, head, '\n\n', g.oget(g.get('GM'), 'KillLog', GCP))
        g.set('DebriefLines', g.pure(KStr + ':ParseIntoArray', SourceString=allt, Delimiter='\n', CullEmptyStrings=False))
        cx_ = g.oget(g.get('GM'), 'CareerIdx', GCP)
        g.set('DebriefCS', False); g.set('DebriefBonIdx', -1)   # SUCC19
        def cdb_():   # C1 career debrief: mission title + original brf_succ (+ bon_desc when the secret was found) / brf_fail "Mission failed !"
            bf_ = g.oget(g.get('GM'), 'BonusFound', GCP)
            bt_ = g.pure(KM + ':SelectString', A=cat(g, '\n', aget(g, 'CarBonT', cx_)), B='', bPickA=bf_)
            ct_ = g.pure(KM + ':SelectString', A=cat(g, aget(g, 'CarSucc', cx_), bt_), B=cat(g, 'Mission failed !', '\n\n', g.oget(g.get('GM'), 'KillLog', GCP)), bPickA=succ)   # SUCC19: success has no title (ref 04)
            g.set('DebriefCS', succ)
            g.set('DebriefBonIdx', g.pure(KM + ':SelectInt', A=g.pure(KA + ':Array_Length', TargetArray=g.pure(KStr + ':ParseIntoArray', SourceString=aget(g, 'CarSucc', cx_), Delimiter='\n', CullEmptyStrings=False)), B=-1,
                                          bPickA=g.expr('s && b', s=succ, b=bf_)))
            g.set('DebriefLines', g.pure(KStr + ':ParseIntoArray', SourceString=ct_, Delimiter='\n', CullEmptyStrings=False))
        g.IF(g.expr('c >= 0', c=cx_), cdb_)
        g.set('Screen', 12)
        g.call(HCP + ':RecordHunt')
        g.call(HCP + ':CareerRecord')   # C1 career
        g.IF(g.pure(KS + ':IsValid', Object=g.get('DiverRef')), lambda: g.call('/Script/Engine.SceneComponent:SetVisibility', self=g.oget(g.get('DiverRef'), 'GunMesh', DCP), bNewVisibility=False, bPropagateToChildren=True))
    g.IF(g.expr('(m >= 4) && (Screen != 12)', m=ms()), toDebrief)
    g.IF(g.expr('(m == 2) || (Screen == 10) || (Screen == 11)', m=ms()), lambda: g.call(HCP + ':DrawGame'))
    g.IF(g.expr('(m == 2) && (Screen < 0)', m=ms()), lambda: g.call(HCP + ':DrawDev'))
    g.IF(g.expr('m == 0', m=ms()), lambda: g.call(HCP + ':MenuCam'))
    g.IF(g.expr('Screen >= 0'), lambda: g.call(HCP + ':DrawMenu'))
    # fix38: loading screen (procedural per-level art, cover-fit 16:9 without stretching, live progress bar)
    def ldraw(alpha, prog, show_tip=True):
        # LETTERBOX72 merged into CAND75: fit 16:9 loading art INSIDE the screen (min, not max) and fill side/top bars seamlessly with edge columns/rows
        sc_ = g.expr('min(VW / 1920.0, VH / 1080.0)')
        tx_ = aget(g, 'LoadTex', g.get('LoadTI'))
        def tint_(): return g.pure(KM + ':MakeColor', R=1.0, G=1.0, B=1.0, A=alpha)
        bx_ = g.expr('max(0.0, (VW - 1920.0*s) / 2.0)', s=sc_); by_ = g.expr('max(0.0, (VH - 1080.0*s) / 2.0)', s=sc_)
        x0_ = g.expr('(VW - 1920.0*s) / 2.0', s=sc_); y0_ = g.expr('(VH - 1080.0*s) / 2.0', s=sc_)
        def bar_(sx, sy, sw, sh, u, v, uw, vh):
            g.call(HUDP + ':DrawTexture', Texture=tx_, ScreenX=sx, ScreenY=sy, ScreenW=sw, ScreenH=sh, TextureU=u, TextureV=v, TextureUWidth=uw, TextureVHeight=vh,
                   TintColor=tint_(), BlendMode='BLEND_Translucent', Scale=1.0)
        g.IF(g.expr('b > 0.5', b=bx_), lambda: (
            bar_(0.0, y0_, bx_, g.expr('1080.0*s', s=sc_), 0.0, 0.0, 0.002, 1.0),
            bar_(g.expr('x + 1920.0*s', x=x0_, s=sc_), y0_, g.expr('VW - (x + 1920.0*s)', x=x0_, s=sc_), g.expr('1080.0*s', s=sc_), 0.998, 0.0, 0.002, 1.0)))
        g.IF(g.expr('b > 0.5', b=by_), lambda: (
            bar_(x0_, 0.0, g.expr('1920.0*s', s=sc_), by_, 0.0, 0.0, 1.0, 0.002),
            bar_(x0_, g.expr('y + 1080.0*s', y=y0_, s=sc_), g.expr('1920.0*s', s=sc_), g.expr('VH - (y + 1080.0*s)', y=y0_, s=sc_), 0.0, 0.998, 1.0, 0.002)))
        g.call(HUDP + ':DrawTexture', Texture=tx_, ScreenX=x0_, ScreenY=y0_,
               ScreenW=g.expr('1920.0*s', s=sc_), ScreenH=g.expr('1080.0*s', s=sc_), TextureU=0.0, TextureV=0.0, TextureUWidth=1.0, TextureVHeight=1.0,
               TintColor=tint_(), BlendMode='BLEND_Translucent', Scale=1.0)
        # R32+R33+R34: Native Deep-Ocean Frosted Glass DIVER TIP Card (only during active loading screen, never flashing Tip #0 during post-load fade-out!)
        if show_tip:
            def draw_tip30():
                im(g, g.get('R32TipTex'), 18.0, 18.0, 492.0, 126.0, c=(1.0, 1.0, 1.0, alpha))
                tx(g, 'DIVER TIP', 32.0, 30.0, 446.0, 0.30, 1, (1.0, 0.88, 0.32, alpha), 1.4)
                tip_raw_ = aget(g, 'LoadTips30', g.get('LoadTipIdx30'))
                tip_lns_ = g.pure(KStr + ':ParseIntoArray', SourceString=tip_raw_, Delimiter='|', CullEmptyStrings=False)
                g.FOREACH(tip_lns_, lambda el, i: tx(g, el, 32.0, g.expr('64.0 + q_i * 20.0', q_i=i), 446.0, 0.23, 1, (0.93, 0.97, 1.0, alpha), 0.9))
            g.IF(g.expr('(n > 0) && (LoadTipIdx30 >= 0) && (LoadTipIdx30 < n)', n=g.pure(KA + ':Array_Length', TargetArray=g.get('LoadTips30'))), draw_tip30)
    def pre_():
        ldraw(1.0, g.pure(KM + ':FClamp', Value=g.expr('0.15 + LoadFrames * 0.04'), Min=0.15, Max=1.0), show_tip=True)
        g.set('LoadFrames', g.expr('LoadFrames + 1'))
        # R30..R34: Hold on loading screen so player has time to read tips; press ANY button/key/click to dive!
        ak1_ = g.expr('k1 || k2 || k3 || k4', k1=kd('SpaceBar'), k2=kd('Enter'), k3=kd('LeftMouseButton'), k4=kd('RightMouseButton'))
        ak2_ = g.expr('k5 || k6 || k7 || k8', k5=kd('Escape'), k6=kd('W'), k7=kd('E'), k8=kd('F'))
        ak2b_ = g.expr('k1 || k2 || k3 || k4', k1=kd('A'), k2=kd('S'), k3=kd('D'), k4=kd('Up'))
        ak2c_ = g.expr('k1 || k2 || k3 || k4', k1=kd('Down'), k2=kd('Left'), k3=kd('Right'), k4=kd('Gamepad_LeftShoulder'))
        ak3_ = g.expr('g1 || g2 || g3 || g4', g1=kd('Gamepad_FaceButton_Bottom'), g2=kd('Gamepad_FaceButton_Right'), g3=kd('Gamepad_FaceButton_Left'), g4=kd('Gamepad_FaceButton_Top'))
        ak4_ = g.expr('g5 || g6 || g7 || g8', g5=kd('Gamepad_RightTrigger'), g6=kd('Gamepad_LeftTrigger'), g7=kd('Gamepad_Special_Right'), g8=kd('Gamepad_RightShoulder'))
        ak5_ = g.expr('d1 || d2 || d3 || d4', d1=kd('Gamepad_DPad_Up'), d2=kd('Gamepad_DPad_Down'), d3=kd('Gamepad_DPad_Left'), d4=kd('Gamepad_DPad_Right'))
        ak_kb_ = g.expr('a || b || c || d', a=ak1_, b=ak2_, c=ak2b_, d=ak2c_)
        ak_gp_ = g.expr('a || b || c', a=ak3_, b=ak4_, c=ak5_)
        any_k30 = g.expr('a || b', a=ak_kb_, b=ak_gp_)
        def prompt_ready30():
            pa30_ = g.expr('0.72 + 0.28 * sin(Now * 3.2)')
            im(g, g.get('R32GlowTex'), 252.0, 706.0, 772.0, 746.0, c=(1.0, 1.0, 1.0, pa30_))
            pr_txt31_ = g.pure(KM + ':SelectString', A='PRESS ANY BUTTON TO DIVE', B='PRESS ANY KEY OR CLICK TO DIVE', bPickA=g.get('GPMode27'))
            tx(g, pr_txt31_, 264.0, 718.0, 496.0, 0.35, 1, (1.0, 0.92, 0.42, pa30_), 1.2)
            off30_ = g.pure(KS + ':ParseParam', InString=g.call(KS + ':GetCommandLine')['ReturnValue'], InParam='RenderOffscreen')
            g.IF(g.expr('(ak && !LoadAnyPrev30) || (off && (LoadFrames >= 30))', ak=any_k30, off=off30_),
                 lambda: (g.play(SND('int_click'), 0.35), g.call(GS + ':OpenLevel', LevelName=aget(g, 'MapLevels', g.get('LoadIdx')), bAbsolute=True, Options=g.get('LoadOpts'))))
        g.IF(g.expr('LoadFrames >= 20'), prompt_ready30)
        g.set('LoadAnyPrev30', any_k30)
    g.IF(g.expr('(Screen == 14) && (LoadIdx >= 0) && (LoadTI >= 0) && (LoadTI < 16)'), pre_, lambda: g.IF(g.expr('(Screen == 14) && (LoadIdx >= 0)'), lambda: g.call(GS + ':OpenLevel', LevelName=aget(g, 'MapLevels', g.get('LoadIdx')), bAbsolute=True, Options=g.get('LoadOpts'))))
    g.IF(g.expr('(Screen != 14) && (LoadTI >= 0) && (LoadTI < 16) && (Now - LoadT0 < 2.0)'),
         lambda: ldraw(g.expr('1.0 - max(0.0, min(1.0, (Now - LoadT0 - 1.2) / 0.8))'), g.expr('0.35 + 0.65 * max(0.0, min(1.0, (Now - LoadT0) / 1.2))'), show_tip=False))
    # Standalone Instant Screenshot Hotkey (F3 — actual PNG captured natively in C++ via FScreenshotRequest::RequestScreenshot so it works 100% in Shipping! Toast starts NEXT frame so it NEVER photobombs the PNG!)
    rt_s33_ = g.pure(GS + ':GetRealTimeSeconds')
    g.IF(g.get('ShotToastPend33'), lambda: (g.set('ShotToastPend33', False), g.set('ShotToastUntil33', g.expr('t + 2.2', t=rt_s33_))))
    f3_dn33_ = kd('F3')
    def do_f3_shot33():
        g.set('ShotToastUntil33', -100.0)
        g.play(SND('int_click'), 0.25)
        g.set('ShotToastPend33', True)
        g.call(KS + ':PrintString', InString='[shot] F3 screenshot requested', bPrintToScreen=False, bPrintToLog=True)
    g.IF(g.expr('k && !F12Prev33 && !BugMode', k=f3_dn33_), do_f3_shot33)
    g.set('F12Prev33', f3_dn33_)
    def draw_shot_toast33():
        sa33_ = g.pure(KM + ':FClamp', Value=g.expr('(ShotToastUntil33 - t) / 0.45', t=rt_s33_), Min=0.0, Max=1.0)
        im(g, g.get('R32BtnTex'), 372.0, 18.0, 652.0, 54.0, c=(1.0, 1.0, 1.0, sa33_))
        tx(g, 'SCREENSHOT SAVED', 380.0, 29.0, 264.0, 0.34, 1, (1.0, 0.92, 0.42, sa33_), 1.2)
    g.IF(g.expr('(t < ShotToastUntil33) && !ShotToastPend33 && !BugMode', t=rt_s33_), draw_shot_toast33)
    BEL.compile_blueprint(Hbp); log('HUD errors', errors(Hbp))
except Exception:
    log('HUD FAIL', traceback.format_exc())

# ============ finalize
for b in [x for x in [globals().get(n) for n in ('SVbp','CSVbp','CTbp','DTbp','BRbp','GMbp','Dbp','Sbp','Pbp','Bbp','Fbp','Cbp','FSbp','CAbp','Hbp','BLbp')] if x]:
    try:
        BEL.compile_blueprint(b); e = errors(b); log('FINAL', b.get_name(), 'errors:', len(e)); [log('   ', x) for x in e[:30]]
        eal.save_loaded_asset(b)
    except Exception: log('final fail', traceback.format_exc())
open(str(_CR_LOGS / "s2.txt"), "w").write('\n'.join(dsl.LOG))
# ---- HUD defaults from the original layout / font tables
try:
    import json as _j
    SRC = (str(_CR_SRC).replace("\\", "/") + "/")
    lay = _j.load(open(SRC + 'layout.json')); fnt = _j.load(open(SRC + 'fonts.json'))
    def _uil_w(s_, k, sp, fn='arial_bold.font'):   # UILAYOUT: Txt() width in layout px (same math as Txt: sum GlyphW*Sc + Sp)
        F_ = fnt[fn]; return sum((((F_['glyphs'][str(ord(c_))][2] - F_['glyphs'][str(ord(c_))][0]) if str(ord(c_)) in F_['glyphs'] else F_['meta']['width'] * 0.5) * k + sp) for c_ in s_)
    def _uil_split(s_, W, k, sp):   # UILAYOUT: wider than W -> 2 lines at the last space (role table: wrap, never auto-shrink)
        return (s_.rsplit(' ', 1)[0] + '|' + s_.rsplit(' ', 1)[1]) if (_uil_w(s_, k, sp) > W and ' ' in s_.strip()) else s_
    def ut(sub, n): return unreal.load_asset('%s/UI/%s/T_%s_%s' % (CORE, sub, sub, n))
    cdo = unreal.get_default_object(Hbp.generated_class())
    lay['mequip'] = _j.load(open(SRC + 'mequip_layout.json'))
    scr = {0: 'mmenu', 1: 'mrandom', 2: 'mcareer', 3: 'mcarmission', 4: 'msettings', 5: 'mhelp', 6: 'mcredits', 7: 'mpaedia', 8: 'mequip', 10: 'gabandon', 11: 'gpause', 12: 'gdebrief', 13: 'gdebrief'}
    cdo.set_editor_property('ScreenBG', [ut('menus', scr[i] + '_bg') if i in scr else None for i in range(16)])   # s20 fix: Screen 14 = loading screen (and 15 spare) had no entry -> 'index 14 of length 14' every frame; no texture = draws nothing
    bs, bi, b1, b2, a1, a2, tn, ts, tp = [], [], [], [], [], [], [], [], []
    for k, nm in scr.items():
        for e in lay.get(nm, []):
            if e['type'] not in ('ui_button', 'ui_menuitem'): continue
            if k == 13: continue  # records: plain debrief panel + its own MAIN MENU button (added below)
            r = e.get('box') or e['rect']; ar = e.get('area') or e['rect']
            if nm == 'mcredits': ar = [0, 0, 1024, 768]; r = [0, 0, 0, 0]
            bs.append(k); bi.append(int(e['id'])); b1.append(unreal.Vector(r[0], r[1], 0)); b2.append(unreal.Vector(r[2], r[3], 0))
            a1.append(unreal.Vector(ar[0], ar[1], 0)); a2.append(unreal.Vector(ar[2], ar[3], 0))
            for lst, sfx in ((tn, 'n'), (ts, 's'), (tp, 'p')): lst.append(ut('menus', '%s_%s' % (e.get('img') or '%s_b%s' % (nm, e['id']), sfx)))
    # debrief / death screen: RETRY (or CLOSE) on the right, plus a MAIN MENU button (original mrandom MAIN MENU art) on the left
    mm_ = [e for e in lay['mrandom'] if e['type'] == 'ui_button' and str(e['id']) == '3'][0]
    mw_, mh_ = mm_['box'][2] - mm_['box'][0], mm_['box'][3] - mm_['box'][1]
    for j_ in range(len(bs)):
        if bs[j_] == 12 and bi[j_] in (2, 3):
            w_ = b2[j_].x - b1[j_].x; x0_ = 724.0 - w_; dx_ = x0_ - b1[j_].x
            b1[j_] = unreal.Vector(b1[j_].x + dx_, b1[j_].y, 0); b2[j_] = unreal.Vector(b2[j_].x + dx_, b2[j_].y, 0)
            a1[j_] = unreal.Vector(a1[j_].x + dx_, a1[j_].y, 0); a2[j_] = unreal.Vector(a2[j_].x + dx_, a2[j_].y, 0)
    bs.append(12); bi.append(9); b1.append(unreal.Vector(300, 640, 0)); b2.append(unreal.Vector(300 + mw_, 640 + mh_, 0))
    a1.append(unreal.Vector(304, 644, 0)); a2.append(unreal.Vector(296 + mw_, 636 + mh_, 0))
    for lst, sfx in ((tn, 'n'), (ts, 's'), (tp, 'p')): lst.append(ut('menus', 'mrandom_b3_%s' % sfx))
    # SUCC19 success buttons: career win = MAIN MENU (left, id 9) + NEXT (right, id 10); random win = one centred MAIN MENU (id 11); fail = MAIN MENU + RETRY (unchanged)
    def _succtex(n_):
        p_ = '%s/UI/menus/T_menus_%s' % (CORE, n_)
        if not eal.does_asset_exist(p_):
            it_ = unreal.AssetImportTask(); it_.filename = SUCC19_TEX + '%s.png' % n_; it_.destination_path = CORE + '/UI/menus'; it_.destination_name = 'T_menus_' + n_
            it_.automated = True; it_.replace_existing = True; it_.save = False
            unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks([it_])
        t_ = unreal.load_asset(p_)
        if t_:
            t_.set_editor_property('mip_gen_settings', unreal.TextureMipGenSettings.TMGS_NO_MIPMAPS); t_.set_editor_property('lod_group', unreal.TextureGroup.TEXTUREGROUP_UI); eal.save_loaded_asset(t_)
        return t_
    j2_ = [j_ for j_ in range(len(bs)) if bs[j_] == 12 and bi[j_] == 2][0]
    bs.append(12); bi.append(10); b1.append(b1[j2_]); b2.append(b2[j2_]); a1.append(a1[j2_]); a2.append(a2[j2_])
    for lst, sfx in ((tn, 'n'), (ts, 's'), (tp, 'p')): lst.append(_succtex('gdebrief_b10_%s' % sfx))
    bs.append(12); bi.append(11); b1.append(unreal.Vector(512 - mw_ / 2, 640, 0)); b2.append(unreal.Vector(512 + mw_ / 2, 640 + mh_, 0))
    a1.append(unreal.Vector(516 - mw_ / 2, 644, 0)); a2.append(unreal.Vector(508 + mw_ / 2, 636 + mh_, 0))
    for lst, sfx in ((tn, 'n'), (ts, 's'), (tp, 'p')): lst.append(ut('menus', 'mrandom_b3_%s' % sfx))
    bs.append(13); bi.append(3); b1.append(unreal.Vector(512 - mw_ / 2, 640, 0)); b2.append(unreal.Vector(512 + mw_ / 2, 640 + mh_, 0))
    a1.append(unreal.Vector(516 - mw_ / 2, 644, 0)); a2.append(unreal.Vector(508 + mw_ / 2, 636 + mh_, 0))
    for lst, sfx in ((tn, 'n'), (ts, 's'), (tp, 'p')): lst.append(ut('menus', 'mrandom_b3_%s' % sfx))
    log('debrief buttons', [(bi[j], b1[j].x, b2[j].x) for j in range(len(bs)) if bs[j] == 12])
    for n_, v_ in [('BtnScreen', bs), ('BtnId', bi), ('BtnBox', b1), ('BtnBox2', b2), ('BtnArea', a1), ('BtnArea2', a2), ('BtnTexN', tn), ('BtnTexS', ts), ('BtnTexP', tp)]:
        cdo.set_editor_property(n_, v_)
    gu, gv, gw, gh = [0.0] * 1024, [0.0] * 1024, [0.0] * 1024, [0.0] * 1024   # STC31: font 3 = stencil shadow atlas (same face layout)
    for fi, fn_ in enumerate(['arial.font', 'arial_bold.font', 'stencil.font', 'stencil.font']):
        F = fnt[fn_]; dw = F['meta']['width'] * 0.5
        for c in range(256): gw[fi * 256 + c] = dw
        for c, rr in F['glyphs'].items():
            c = int(c)
            if c < 256: gu[fi * 256 + c], gv[fi * 256 + c], gw[fi * 256 + c], gh[fi * 256 + c] = rr[0], rr[1], rr[2] - rr[0], rr[3] - rr[1]
    for n_, v_ in [('GlyphU', gu), ('GlyphV', gv), ('GlyphW', gw), ('GlyphH', gh)]: cdo.set_editor_property(n_, v_)
    cdo.set_editor_property('FontTex', [ut('fonts', 'arial'), ut('fonts', 'arial_bold_ext'), ut('fonts', 'stencil_ext'), ut('fonts', 'stencil_shadow_ext')])   # STC31: + stencil shadow   # UIFONT: ext atlases (digits : / - etc.)
    cdo.set_editor_property('FontH', [256.0, 512.0, 256.0, 256.0])   # STC31   # UIFONT: per-font atlas height for Txt V
    tl = [('ui', n) for n in ['hud_left_top', 'hud_left_bottom', 'hud_right', 'oxy_left1', 'oxy_left2', 'oxy_left3', 'oxy_right1', 'oxy_right2', 'oxy_right3',
          'dir_bubble', 'red_cross', 'health_base', 'diver_health', 'ammo', 'ctrl_light_off', 'ctrl_light_green', 'ctrl_light_orange', 'ctrl_light_red', 'player_hit']] + \
         [('ui2', 'cross_hair'), ('ui', 'shark_hback'), ('ui', 'shark_health')] + [None] * 8 + [('menus', 'ov_mrandom')] + [('menus', 'ov_mhelp_%d' % i) for i in range(20, 27)] + [('menus', 'ov_gabandon_1')] + [None] + [('menus', 'ov_mrandom_%d' % i) for i in range(16)]
    texs = [ut(*t) if t else None for t in tl]
    log('HUD tex missing', [tl[i] for i, t in enumerate(texs) if tl[i] and t is None])
    texs = texs + [ut('menus', 'ov_mrandom_%d' % MODREG36.BUILTIN_LEVELS.index(e_['base_level'])) for e_ in MODLV]   # R24: 16 stock random levels (SunkenCity hidden), mod overlays at Tex[56 + k]
    cdo.set_editor_property('Tex', texs)
    # fix33 + CAND75r8/r11: VIEW overlay textures (Goggles, Vignette, Surfacing Droplets, Mask Breath-Fog, Bite Blood-Glass)
    VTD = CORE + '/UI/view'; vt_ = {}
    for vn_ in ('T_View_Goggles', 'T_View_Vignette', 'T_View_Droplets', 'T_View_MaskFog', 'T_View_MaskBlood'):
        vp_ = '%s/%s' % (VTD, vn_)
        if not eal.does_asset_exist(vp_):
            it_ = unreal.AssetImportTask(); it_.filename = SRC + '/view/%s.png' % vn_; it_.destination_path = VTD; it_.destination_name = vn_
            it_.automated = True; it_.replace_existing = True; it_.save = False
            unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks([it_])
        t_ = unreal.load_asset(vp_)
        if t_:
            t_.set_editor_property('compression_settings', unreal.TextureCompressionSettings.TC_EDITOR_ICON)
            t_.set_editor_property('mip_gen_settings', unreal.TextureMipGenSettings.TMGS_NO_MIPMAPS)
            t_.set_editor_property('lod_group', unreal.TextureGroup.TEXTUREGROUP_UI)
            t_.set_editor_property('srgb', True); eal.save_loaded_asset(t_)
        vt_[vn_] = t_
    log('view tex', {k: bool(v) for k, v in vt_.items()})
    # fix38 + R24: per-level loading screens (16 stock levels; SunkenCity hidden from menus)
    LTD = CORE + '/UI/loading'; lt_ = []
    for ln_ in ['TahitiIsland', 'HawaiiWreck', 'RockGate', 'AfricaReef', 'CaribicReef', 'MontereyReef', 'PalauReef', 'CrackCanyon', 'AjantaTemple', 'AustraliaReef', 'CaliforniaBeach', 'CaribicWreck', 'CubaCaves', 'FloridaPlatform', 'Mystery', 'RhodosTemple']:
        lp_ = '%s/T_Load_%s' % (LTD, ln_)
        if not eal.does_asset_exist(lp_):
            it_ = unreal.AssetImportTask(); it_.filename = SRC + '/loading/T_Load_%s.png' % ln_; it_.destination_path = LTD; it_.destination_name = 'T_Load_' + ln_
            it_.automated = True; it_.replace_existing = True; it_.save = False
            unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks([it_])
        t_ = unreal.load_asset(lp_)
        if t_:
            t_.set_editor_property('mip_gen_settings', unreal.TextureMipGenSettings.TMGS_NO_MIPMAPS); t_.set_editor_property('lod_group', unreal.TextureGroup.TEXTUREGROUP_UI); eal.save_loaded_asset(t_)
        lt_.append(t_)
    log('loading tex', sum(1 for t in lt_ if t)); cdo.set_editor_property('LoadTex', lt_)
    cdo.set_editor_property('ViewTexG', vt_['T_View_Goggles']); cdo.set_editor_property('ViewTexV', vt_['T_View_Vignette']); cdo.set_editor_property('ViewTexDrop', vt_.get('T_View_Droplets')); cdo.set_editor_property('ViewTexFog', vt_.get('T_View_MaskFog')); cdo.set_editor_property('ViewTexBlood', vt_.get('T_View_MaskBlood'))
    # R30: Native Xbox glyph sheet, Settings Controller Layout Diagram & Loading Screen Diver Tips!
    _xbg30 = unreal.load_asset('/Game/Shark/Core/UI/T_XboxGlyphs30')
    _xbd30 = unreal.load_asset('/Game/Shark/Core/UI/T_XboxDiagram30')
    if _xbg30: cdo.set_editor_property('XboxGlyphTex', _xbg30)
    if _xbd30: cdo.set_editor_property('XboxDiagTex', _xbd30)
    cdo.set_editor_property('LoadTips30', [
        'USE YOUR KNIFE TO FEND OFF SMALLER SHARKS.|SMALLER SHARKS TEND TO RETREAT WHEN THREATENED.',
        'CONSIDER HEAVIER EQUIPMENT WHEN DEALING|WITH LARGER THREATS.',
        'FLARES WILL HELP YOU SEE IN DARK DEPTHS,|BUT MAY ATTRACT UNWANTED ATTENTION.',
        'USE THE AIR BLADDER TO QUICKLY SURFACE|AND RESUPPLY AT THE BOAT.',
        "DON'T LINGER AROUND YOUR OWN BAIT DROPS.",
        'BANGSTICKS, WHILE POWERFUL, REQUIRE YOU TO BE|DANGEROUSLY CLOSE TO USE EFFECTIVELY.',
        'MOST MAPS HAVE SECRETS TO FIND IN CAREER MODE.|FIND THEM TO UNLOCK NEW GEAR.',
        'AIM FOR THE HEAD - HEADSHOTS DEAL MASSIVE EXTRA|DAMAGE TO GREAT WHITES AND LARGE SHARKS.',
    ])
    log('R30 xbox/tips cdo', bool(_xbg30), bool(_xbd30))
    # fix34: HQ caustics light function
    try:
        import caustics_hq; cl_, cm_ = caustics_hq.build(log)
        dcdo_ = unreal.get_default_object(Dbp.generated_class()); dcdo_.set_editor_property('CausLvl', cl_); dcdo_.set_editor_property('CausMI', cm_)
    except Exception: log('CAUSTICS FAIL', traceback.format_exc())
    try:
        import headlamp; headlamp.cdo(Dbp, log)   # step5
    except Exception: log('HEADLAMP FAIL', traceback.format_exc())
    try: DL25.cdo(Dbp, Hbp, log)   # S25 F: key tables (Diver + HUD) and the default key
    except Exception: log('DIVELIGHT FAIL', traceback.format_exc())
    try: DLG.cdo(Dbp, log)   # S25 G
    except Exception: log('DIVELIGHT G FAIL', traceback.format_exc())
    cdo.set_editor_property('MapLevels', ['/Game/Shark/Maps/L_' + n for n in ['TahitiIsland', 'HawaiiWreck', 'RockGate', 'AfricaReef', 'CaribicReef', 'MontereyReef', 'PalauReef', 'CrackCanyon',
                            'AjantaTemple', 'AustraliaReef', 'CaliforniaBeach', 'CaribicWreck', 'CubaCaves', 'FloridaPlatform', 'Mystery', 'RhodosTemple']])   # R24: 16 stock maps (L_SunkenCity hidden from menus, kept on disk)
    # GameMode defaults: pawn, HUD, original weapon list and Hawaii random-hunt shark list
    gcdo = unreal.get_default_object(GMc)
    gcdo.set_editor_property('default_pawn_class', Dc); gcdo.set_editor_property('hud_class', Hbp.generated_class())
    wl = [unreal.load_asset(a.package_name.__str__()) for a in unreal.AssetRegistryHelpers.get_asset_registry().get_assets_by_path(CORE + '/Data') if str(a.asset_name).startswith('DA_W_')]
    wl.sort(key=lambda o: o.get_name())
    NWB = len(wl); MOD_W = []   # R27: ZERO mod weapons — original stock weapons ONLY!
    gcdo.set_editor_property('Weapons', wl)
    try:   # NR71: tier per Weapons[] entry = column of the 3x3 WEAPONS grid (weapon00/03/06 = col 1, 01/04/07 = col 2, 02/05/08 = col 3); knife 0; mod weapons use their base weapon's column
        _mb71 = {}
        for e_ in MODREG36.entries(REG36, 'weapons'):
            if e_.get('asset'): _mb71[e_['asset'].get_name()] = str(e_.get('base', ''))
        def _wt71(o_):
            n_ = o_.get_name(); m_ = re.search(r'weapon(\d\d)_', _mb71.get(n_, n_))
            return (int(m_.group(1)) % 3) + 1 if m_ else (0 if 'knife' in n_.lower() else 3)
        WT71 = [_wt71(o_) for o_ in wl]
        gcdo.set_editor_property('WTier71', WT71); log('NR71 weapon tiers', list(zip([o_.get_name() for o_ in wl], WT71)))
    except Exception as e71: log('NR71 WTier71 FAIL', e71)
    # HUD weapon picture per ui.def hud_image: band spearguns -> dartgun, piston/pneumatic -> pneugun, sticks/knife -> harpoon
    for o_ in wl:
        n_ = o_.get_name(); k_ = 'dartgun' if 'band' in n_ else ('pneugun' if ('pneu' in n_ or 'pist' in n_) else 'harpoon')
        t_ = unreal.load_asset('/Game/Shark/Core/UI/ui/T_ui_' + k_)
        if t_: o_.set_editor_property('HudIconTex', t_); eal.save_loaded_asset(o_)
        log('hud icon', n_, k_, t_ is not None)
    gcdo.set_editor_property('SharkTypes', [unreal.load_asset('%s/Data/DA_S_%s' % (CORE, n)) for n in ('wtip_var', 'blue_var', 'bull_var')])
    gcdo.set_editor_property('Diver', unreal.load_asset(CORE + '/Data/DA_Diver'))
    # R18: ABOVE WATER vs BELOW WATER 32-slider F8 Dev Studio metadata (DevTuneV6_)
    _dev_spec = [
        # Tab 0: 1:ABOVE (0..7) — ABOVE WATER ONLY
        ('TOP OCEAN BRI',     0.200, 3.000, 0.050),
        ('TOP CLEAR (0=OPQ)', 0.000, 1.000, 0.050),
        ('WAVE HEIGHT',       0.000, 28.00, 1.000),
        ('BOAT BRI (ABOVE)',  0.100, 3.000, 0.050),
        ('LAND/ROCK (ABOVE)', 0.100, 3.000, 0.050),
        ('SUN BRIGHTNESS',    0.000, 15.00, 0.250),
        ('SKY FILL LIGHT',    0.000, 4.000, 0.050),
        ('SCREEN GAMMA',      0.600, 1.600, 0.050),
        # Tab 1: 2:BELOW (8..15) — BELOW WATER FOG & SURFACE
        ('UW FOG BRIGHT',     0.100, 3.000, 0.050),
        ('UW FOG RED',        0.000, 1.000, 0.020),
        ('UW FOG GREEN',      0.000, 1.000, 0.020),
        ('UW FOG BLUE',       0.000, 1.000, 0.020),
        ('DEEP DARK RATIO',   0.050, 1.000, 0.050),
        ('UW FOG VIS (M)',    4.000, 50.00, 1.000),
        ('DEPTH DARKEN',      0.000, 0.200, 0.005),
        ('UW SURFACE BRI',    0.100, 3.000, 0.050),
        # Tab 2: 3:UW WORLD (16..23) — BELOW WATER GROUND, VEG & SHARKS
        ('UW GROUND BRI',     0.050, 3.000, 0.050),
        ('UW GROUND TINT R',  0.200, 2.000, 0.050),
        ('UW GROUND TINT G',  0.200, 2.000, 0.050),
        ('UW GROUND TINT B',  0.200, 2.000, 0.050),
        ('UW VEG BRIGHT',     0.050, 3.000, 0.050),
        ('SHARK BRIGHT',      0.200, 3.000, 0.050),
        ('CAUSTICS STR',      0.000, 3.000, 0.100),
        ('PLANT SWAY',        0.000, 3.000, 0.100),
        # Tab 3: 4:UW FX (24..31) — UNDERWATER SURFACE FX, SNOW & TORCH
        ('UW SURFACE REFL',   0.000, 2.000, 0.050),
        ('UW SURFACE FOG',    0.000, 1.000, 0.050),
        ('WATER DISTORT',     0.000, 0.500, 0.020),
        ('SNOW DENSITY',      0.000, 3.000, 0.100),
        ('SNOW BRIGHT',       0.100, 3.000, 0.100),
        ('SNOW SIZE',         0.300, 3.000, 0.100),
        ('TORCH POWER',       0.000, 400.0, 10.00),
        ('TORCH BEAM/SNOW',   0.000, 3.000, 0.100),
        # Tab 4: 5:ABYSS (32..42) — R23..R27 ABYSS PLANE, SURFACE TINT, SUBMERGED BOAT BRI, OUTSIDE SKY, WATER SURFACE BRI & SURFACE TINT FROM BELOW!
        ('ABYSS START (M)',   0.000, 60.00, 1.000),
        ('ABYSS GRADIENT',    0.000, 2.000, 0.050),
        ('SURF TINT RED',     0.200, 2.000, 0.050),
        ('SURF TINT GRN',     0.200, 2.000, 0.050),
        ('SURF TINT BLU',     0.200, 2.000, 0.050),
        ('BOAT BRI (BELOW)',  0.200, 3.000, 0.050),
        ('OUTSIDE SKY BRI',   0.200, 2.500, 0.050),
        ('WATER SURF BRI',    0.200, 2.500, 0.050),
        ('UNDER SURF R',      0.200, 2.000, 0.050),
        ('UNDER SURF G',      0.200, 2.000, 0.050),
        ('UNDER SURF B',      0.200, 2.000, 0.050),
        ('FISH / WILDLIFE BRI', 0.100, 3.000, 0.050),
    ]
    gcdo.set_editor_property('DevNames', [x[0] for x in _dev_spec])
    gcdo.set_editor_property('DevMin',   [float(x[1]) for x in _dev_spec])
    gcdo.set_editor_property('DevMax',   [float(x[2]) for x in _dev_spec])
    gcdo.set_editor_property('DevStep',  [float(x[3]) for x in _dev_spec])
    _mpc_dl = unreal.load_asset('/Game/Shark/Core/FX/MPC_DiveLight')
    if _mpc_dl: gcdo.set_editor_property('DevMPC', _mpc_dl)
    # R18: Populate DevLvlKeys + DevPPMats/DevSFMats/DevTopMats/DevScatMats directly on BP_SharkGameMode CDO for ALL 17 playable maps!
    try:
        _ar_dev = unreal.AssetRegistryHelpers.get_asset_registry()
        _w_assets = _ar_dev.get_assets_by_path('/Game/Shark/Water/Materials', recursive=True)
        _top_by_name = {str(a.asset_name): str(a.package_name) for a in _w_assets if str(a.asset_name).startswith('MI_WaterTop_')}
        _scat_def = next((unreal.load_asset(p_) for p_ in ('/Game/Shark/Levels/Common/Materials/M_PP_Scatter', '/Game/Shark/Water/Materials/M_PP_Scatter') if eal.does_asset_exist(p_)), None)
        _dev_lvls = ['TahitiIsland', 'HawaiiWreck', 'RockGate', 'AfricaReef', 'CaribicReef', 'MontereyReef', 'PalauReef', 'CrackCanyon',
                     'AjantaTemple', 'AustraliaReef', 'CaliforniaBeach', 'CaribicWreck', 'CubaCaves', 'FloridaPlatform', 'Mystery', 'RhodosTemple', 'SunkenCity']
        _dk, _dpp, _dsf, _dtop, _dsc = [], [], [], [], []
        def _find_lvl_mat(lvl_name, exact_cands, base_mat_name):
            for cp_ in exact_cands:
                if eal.does_asset_exist(cp_):
                    m_ = unreal.load_asset(cp_)
                    if m_: return m_
            for a_ in _ar_dev.get_assets_by_path('/Game/Shark/Levels/' + lvl_name, recursive=True):
                if 'Material' not in str(a_.asset_class_path.asset_name): continue
                m_ = unreal.load_asset(str(a_.package_name))
                if m_ and hasattr(m_, 'get_base_material') and m_.get_base_material() and m_.get_base_material().get_name() == base_mat_name:
                    return m_
            return None
        for _ln in _dev_lvls:
            _pp_m = _find_lvl_mat(_ln, ['/Game/Shark/Levels/%s/Water/MI_PP_Water' % _ln, '/Game/Shark/Levels/%s/Materials/MI_PP_Water' % _ln, '/Game/Shark/Water/Materials/MI_PP_Water_%s' % _ln], 'M_PP_Water_Faithful')
            _sf_m = _find_lvl_mat(_ln, ['/Game/Shark/Levels/%s/Water/MI_WaterSurface' % _ln, '/Game/Shark/Levels/%s/Materials/MI_WaterSurface' % _ln, '/Game/Shark/Water/Materials/MI_WaterSurface_%s' % _ln], 'M_WaterSurface_Faithful')
            _tp_cands = ['/Game/Shark/Water/Materials/MI_WaterTop_%s_0' % _ln, '/Game/Shark/Water/Materials/MI_WaterTop_%s' % _ln, '/Game/Shark/Levels/%s/Water/MI_WaterTop' % _ln]
            for _tn, _tp in sorted(_top_by_name.items()):
                if ('_' + _ln.lower() + '_') in ('_' + _tn.lower() + '_') or _tn.lower().endswith('_' + _ln.lower()):
                    if _tp not in _tp_cands: _tp_cands.append(_tp)
            _tp_m = _find_lvl_mat(_ln, _tp_cands, 'M_WaterTop_Real')
            _sc_m = _find_lvl_mat(_ln, ['/Game/Shark/Levels/Common/Materials/MI_PP_Scatter_%s' % _ln, '/Game/Shark/Levels/%s/Water/MI_PP_Scatter' % _ln, '/Game/Shark/Water/Materials/MI_PP_Scatter_%s' % _ln], 'M_PP_Scatter') or _scat_def
            _dk.append('L_' + _ln); _dpp.append(_pp_m); _dsf.append(_sf_m); _dtop.append(_tp_m); _dsc.append(_sc_m)
        gcdo.set_editor_property('DevLvlKeys', _dk)
        gcdo.set_editor_property('DevPPMats', _dpp)
        gcdo.set_editor_property('DevSFMats', _dsf)
        gcdo.set_editor_property('DevTopMats', _dtop)
        gcdo.set_editor_property('DevScatMats', _dsc)
        # R31+R36 (v1.0.6): Bake ALL 16/16 canonical map presets (incl. 4 newly user-tuned DevTuneV6 maps) directly onto GM CDO!
        _R31_BAKED_PRESETS = {
            'L_AfricaReef':     [0.6119, 0.2000,   6.0,     1.0,      1.0646,  2.6413,  0.6,    0.92,   3.0,    0.018,  0.0659, 0.052,    0.6992,   36.9,      0.1529,   3.0,      1.1509,   0.9657,   1.0,      0.9396, 1.0141,   1.4235,   2.2065,   1.337,    1.1754,   0.0746,   0.2764,   2.8239, 1.0,      1.0,      120.0,      1.7196,    0.0,      2.0,      1.0,    1.5396, 1.0,    1.35,     0.2,    0.2,    1.0,     1.0,      1.0, 1.6866],
            'L_AjantaTemple':   [0.5226, 0.1210,  12.0,     1.5437,   1.3588,  6.471,   3.0,    0.92,   3.0,    0.001,  0.056,  0.043,    0.757,    28.366667, 0.136667, 2.6112,   1.0654,   1.0,      1.0,      1.0,    0.3728,   1.0745,   1.9543,   1.0,      0.6,      0.0,      0.08,     2.3283, 1.0,      1.0,      149.2754,   2.1022,    4.478261, 1.053623, 0.3291, 0.5952, 0.3239, 1.35,     0.9583, 1.545,  1.0,     1.0,      1.0, 1.0],
            'L_AustraliaReef':  [0.2,    0.0000,   7.5,     0.610652, 1.0814,  0.0,     0.5884, 0.58,   0.802,  0.005,  0.032,  0.0486,   0.4658,   21.9667,   0.0,      0.1,      1.0654,   1.372609, 0.5065,   0.4909, 0.065,    0.9284,   0.3109,   1.8848,   0.4275,   0.808,    0.08,     2.6761, 0.181957, 1.3389,   136.521739, 1.745652, 14.0,      0.75,     0.8039, 0.8196, 0.6943, 1.35,     1.9717, 0.865,  1.0,     1.0,      1.0, 1.0],
            'L_CaliforniaBeach':[1.1,    0.2000,   9.0,     1.0,      1.15,    6.6,     1.5,    0.92,   1.4125, 0.035,  0.14,   0.125,    0.74,     22.725,    0.0,      1.25,     1.75,     1.0,      1.0,      1.0,    1.75,     0.676812, 1.6,      1.0,      0.6,      0.0,      0.08,     1.0,    1.0,      1.0,      120.0,      1.0,       0.0,      2.0,      1.0,    1.0,    1.0,    1.35,     1.0,    1.0,    1.0,     1.0,      1.0, 0.921667],
            'L_CaribicReef':    [1.1,    0.2000,  12.0,     1.0,      1.15,    6.3,     1.813,  0.8978, 1.2159, 0.0239, 0.1611, 0.1923,   0.5808,   63.125,    0.0126,   1.25,     0.3728,   1.0,      1.0,      1.0,    0.1847,   0.7499,   1.6,      1.5283,   1.1522,   0.0,      0.1228,   1.7978, 0.7451,   1.245,    120.0,      1.0,       0.0,      1.042,    1.0,    1.0074, 1.0,    1.35,     1.0,    1.0,    1.0,     0.6996,   1.0, 0.4089],
            'L_CaribicWreck':   [0.6281, 0.2000,  18.0,     1.0,      1.15,    6.684783,1.6,    0.92,   2.6449, 0.012,  0.0424, 0.1297,   0.423804, 27.1667,   0.0271,   0.9721,   0.672065, 1.0,      1.0,      1.0,    1.133804, 1.0988,   2.5457,   1.6761,   0.6,      0.0,      0.08,     1.34275,1.0,      1.0,      203.76812,  1.63261,   0.0,      1.395652, 1.0,    1.0,    1.1326, 1.569565, 1.0,    0.525,  1.0,     1.0,      1.0, 1.0],
            'L_CrackCanyon':    [0.8716, 0.1268,  12.9652,  1.1822,   1.15,    0.0,     0.0,    0.9529, 0.7956, 0.01,   0.026,  0.0572,   0.668877, 28.766667, 0.023043, 1.1822,   0.1505,   1.0,      1.0,      1.0,    0.1163,   1.058261, 1.6,      1.7457,   0.2826,   0.0,      0.217,    2.0761, 0.7956,   1.0,      267.536232, 2.25,      0.0,      1.088406, 1.0,    0.9917, 1.0,    0.8635,   0.3583, 0.2183, 0.80913, 0.741304, 1.0, 0.3837],
            'L_CubaCaves':      [0.72,   0.2000,  12.0,     1.0,      1.15,    6.2,     2.6,    0.92,   1.4125, 0.012,  0.078,  0.1,      0.4789,   25.3,      0.0,      1.25,     0.7747,   1.0,      1.0,      1.0,    0.2531,   0.6362,   1.6,      1.0,      0.6,      0.0,      0.1214,   2.2761, 0.3837,   2.9276,   120.0,      1.0,      14.0,      0.75,     1.0,    1.0,    1.0,    1.35,     1.0,    0.2,    1.0,     1.0,      1.0, 1.0],
            'L_FloridaPlatform':[0.2,    0.0000,  18.0,     1.0898,   0.4173,  0.2065,  0.2058, 0.8341, 0.4005, 0.007,  0.026,  0.048,    0.4183,   11.9667,   0.0068,   0.1,      0.0821,   0.4335,   0.5222,   0.3291, 0.1248,   0.7499,   1.05,     1.3022,   0.6,      0.0,      0.1286,   1.2065, 1.0,      0.8146,    86.6667,   0.8848,   14.0,      0.75,     0.2874, 0.3448, 0.4543, 1.35,     1.0,    1.0,    1.0,     1.0,      1.0, 1.0],
            'L_HawaiiWreck':    [0.8959, 0.1848,   7.5,     2.1573,   1.15,    6.4674,  1.7478, 0.92,   2.8466, 0.0075, 0.0225, 0.0486,   1.0,      23.1667,   0.0,      0.182,    0.5695,   1.4248,   0.9448,   0.5796, 0.9884,   1.1313,   1.7283,   0.9891,   2.0,      0.5123,   0.3591,   1.8761, 0.6863,   0.8459,   120.0,      1.0,       0.0,      1.6855,   0.997,  1.0,    1.1326, 1.1151,   1.6983, 0.305,  1.0,     1.0,      1.0, 1.0],
            'L_MontereyReef':   [0.7,    0.057246,12.0,     1.0,      1.15,    6.0,     2.8,    0.92,   3.0,    0.016,  0.075,  0.1239,   0.6303,   47.3,      0.1732,   3.0,      1.492935, 1.837,    1.560435, 1.357,  1.5442,   0.895942, 1.6674,   1.3196,   1.4826,   1.0,      0.262,    1.9891, 0.736739, 1.0,      120.0,      1.0,       0.0,      2.0,      1.0,    1.0,    1.0,    1.5533,   1.0,    0.2,    1.0,     1.0,      1.0, 1.0],
            'L_Mystery':        [0.28,   0.2000,   7.0,     1.0,      1.15,    0.28,    0.85,   0.92,   1.4125, 0.007,  0.028,  0.044,    0.5443,   22.725,    0.0041,   1.199058, 1.4929,   1.0,      1.0,      1.0,    1.4929,   1.106957, 1.6,      1.0,      0.6,      0.0,      0.08,     1.0,    1.0,      1.0,      120.0,      1.0,       3.782609, 0.75,     1.0,    1.0,    1.0,    1.0907,   1.0,    1.0,    1.0,     1.0,      1.0, 1.745435],
            'L_PalauReef':      [0.3765, 0.0225,  12.0,     0.3669,   0.6107,  0.8587,  0.4377, 0.92,   0.577,  0.005,  0.028,  0.036,    0.4928,   24.3667,   0.2,      0.2744,   0.1419,   1.0,      1.0,      1.0,    0.1761,   0.9365,   1.6,      2.9283,   0.6,      0.0,      0.08,     1.0,    1.0,      1.0,      120.0,      1.0,      14.0,      0.75,     1.0,    1.0,    0.8613, 1.35,     1.0517, 0.205,  1.0,     1.0,      1.0, 0.4341],
            'L_RhodosTemple':   [0.2,    0.2000,  12.0,     1.5605,   1.15,    1.0761,  2.6406, 0.92,   1.4125, 0.014,  0.062,  0.076,    0.3247,   22.2333,   0.0,      0.1,      0.9371,   1.0,      1.0,      1.0,    1.339,    1.0826,   2.006522, 1.7196,   0.537681, 0.506522, 0.08,     3.0,    0.198768, 2.990217, 120.0,      1.032609, 14.0,      0.75,     1.0,    1.0,    1.0,    1.35,     1.0,    1.0,    1.0,     1.0,      1.0, 1.0],
            'L_RockGate':       [0.4901, 0.0775,  12.0,     1.9472,   1.8463,  8.4674,  3.2,    0.92,   3.0,    0.018,  0.063,  0.1152,   0.4754,   23.8333,   0.0,      2.3843,   2.7926,   1.6126,   0.9917,   1.3726, 2.3309,   1.375,    2.3109,   1.0,      0.6,      0.0,      0.08,     1.0,    1.0,      1.0,      120.0,      1.0,      14.0,      0.75,     0.4126, 0.4335, 0.5639, 1.35,     1.005,  1.0983, 1.0,     1.0,      1.0, 1.0],
            'L_TahitiIsland':   [0.7336, 0.028261,12.0,     1.0,      1.15,   10.5978,  2.2,    0.74,   3.0,    0.0399, 0.2196, 0.306522, 0.597283, 36.9,      0.022464, 3.0,      3.0,      1.28913,  1.2474,   1.2735, 2.459167, 2.1539,   2.4935,   1.006522, 1.54058,  0.103623, 0.180797, 0.7109, 1.0,      1.0,      120.0,      1.0,       0.0,      2.0,      0.7152, 0.8404, 0.7361, 3.0,      2.5,    1.665,  1.0,     1.0,      1.0, 2.11529],
        }
        _bk_has, _bk_vals = [], []
        for _k in _dk:
            if _k in _R31_BAKED_PRESETS:
                _bk_has.append(True); _bk_vals.extend([float(x) for x in _R31_BAKED_PRESETS[_k]])
            else:
                _bk_has.append(False); _bk_vals.extend([0.0] * 44)
        gcdo.set_editor_property('DevBakeHas31', _bk_has)
        gcdo.set_editor_property('DevBakeVals31', _bk_vals)
        log('R31 DevStudio maps', len(_dk), 'baked_presets', sum(1 for x in _bk_has if x), 'pp_ok', sum(1 for x in _dpp if x), 'sf_ok', sum(1 for x in _dsf if x), 'top_ok', sum(1 for x in _dtop if x), 'scat_ok', sum(1 for x in _dsc if x))
    except Exception:
        log('R18 DEV MATS FAIL', traceback.format_exc())
    # SP30 sharkpick: species pool (species order = shark_rules 'species' = bit order), per-map allow bits keyed by the runtime level name L_<Name>
    #  (rules keys are levels_cfg snake keys, e.g. crack_canyon -> Name CrackCanyon -> L_CrackCanyon; a Pascal key is matched case/underscore-insensitive too)
    try:
        _spc = json.load(open(str(_CR_SRC / "levels_cfg.json"))); _sps = [s_ for s_, _l in SP30_UI]
        _spp = []; _spf = []; _spn = []
        for s_ in _sps:
            al_ = [n_ for n_ in SP30_J['species_assets'].get(s_, []) if unreal.EditorAssetLibrary.does_asset_exist('%s/Data/%s' % (CORE, n_))]
            miss_ = [n_ for n_ in SP30_J['species_assets'].get(s_, []) if n_ not in al_]
            if miss_: log('SHARKPICK WARN missing assets', s_, miss_)
            _spf.append(len(_spp)); _spn.append(len(al_)); _spp += [unreal.load_asset('%s/Data/%s' % (CORE, n_)) for n_ in al_]
        def _spbits(names): return sum(1 << i_ for i_, s_ in enumerate(_sps) if s_ in names and _spn[i_] > 0)
        _spbase = _spbits([s_ for s_, v_ in SP30_J['defaults']['allow'].items() if v_])
        _spk = []; _spm = []
        _norm = lambda s_: s_.replace('_', '').lower()
        for k_, ov_ in SP30_J.get('map_overrides', {}).items():
            if k_.startswith('_'): continue
            kk_ = k_ if k_ in _spc else next((c_ for c_, e_ in _spc.items() if isinstance(e_, dict) and (_norm(c_) == _norm(k_) or _norm(e_.get('Name', '')) == _norm(k_))), None)
            if kk_ is None or not _spc[kk_].get('Name'): log('SHARKPICK FAIL map key not in levels_cfg', k_); continue
            _spk.append('L_' + _spc[kk_]['Name']); _spm.append(_spbits(ov_.get('allow', [])))
        for p_, v_ in (('SpPool', _spp), ('SpFirst', _spf), ('SpCnt', _spn), ('SpMapKeys', _spk), ('SpMapAllow', _spm), ('SpBaseAllow', _spbase)): gcdo.set_editor_property(p_, v_)
        log('sharkpick rules', SP30_RULES, 'species', _sps, 'counts', _spn, 'base', _spbase, 'maps', list(zip(_spk, _spm)))
    except Exception: log('SHARKPICK FAIL', traceback.format_exc())
    # ---- fix36 mods: registry merge (sharks, random-mission variants, fog materials) + built-in tables exported in the mod format
    try:
        for e_ in MODREG36.entries(REG36, 'weapons'):
            if e_.get('asset'):
                b_ = unreal.load_asset('%s/Data/DA_W_%s' % (CORE, e_['base'])); e_['asset'].set_editor_property('HudIconTex', b_.get_editor_property('HudIconTex')); eal.save_loaded_asset(e_['asset'])
        MOD_S = {}   # R27: ZERO mod sharks — original stock sharks ONLY!
        _cfg = json.load(open(str(_CR_SRC / "levels_cfg.json")))
        _bpool = sorted([str(a.asset_name) for a in unreal.AssetRegistryHelpers.get_asset_registry().get_assets_by_path(CORE + '/Data') if str(a.asset_name).startswith('DA_S_')])
        _pool = [unreal.load_asset('%s/Data/%s' % (CORE, n)) for n in _bpool] + list(MOD_S.values())
        _pkey = [n[5:] for n in _bpool] + list(MOD_S.keys())
        _vis_bl = [k for k in MODREG36.BUILTIN_LEVELS if k != 'sunken_city']   # R24: hide Sunken City from player lists
        _fog = []; ML_ = list(cdo.get_editor_property('MapLevels')); MO_ = [''] * len(ML_); MT_ = [_cfg[k]['map_title'].upper() for k in _vis_bl]
        cdo.set_editor_property('SharkQty31', [0] * 9)
        unreal.get_default_object(SVbp.generated_class()).set_editor_property('SharkQty31', [0] * 9)
        for e_ in MODLV:
            N_ = _cfg[e_['base_level']]['Name']; o_ = '?mod=' + e_['uid']
            ix_ = [str(_pkey.index(r[1])) for r in e_['shark_refs'] if r[1] in _pkey]
            if ix_: o_ += '?sh=' + '+'.join(ix_)
            if e_['max_sharks']: o_ += '?mxs=%d' % e_['max_sharks']
            if abs(e_['fog_density_scale'] - 1.0) > 1e-6:
                fp_ = '/Game/Shark/Levels/%s/Water/MI_PP_Water' % N_; fm_ = unreal.load_asset(fp_)
                if fm_ is None: MODREG36.log('ERROR %s: fog material %s missing - fog scale ignored' % (e_['uid'], fp_))
                else:
                    if fm_ not in _fog: _fog.append(fm_)
                    o_ += '?fogm=%d?fogk=%.3f' % (_fog.index(fm_), e_['fog_density_scale'])
            ML_.append('/Game/Shark/Maps/L_' + N_); MO_.append(o_); MT_.append(e_['title'])
            MODREG36.log('random mission %d: %s on L_%s %s' % (len(ML_) - 1, e_['title'], N_, o_))
        cdo.set_editor_property('MapLevels', ML_); cdo.set_editor_property('MapOpt', MO_); cdo.set_editor_property('MapTitle', MT_)
        gcdo.set_editor_property('ModSharkPool', _pool); gcdo.set_editor_property('ModFogMats', _fog)
        MODREG36.write_builtin('levels', [dict(id=k, title=_cfg[k]['map_title'], map='/Game/Shark/Maps/L_' + _cfg[k]['Name'], sharks=_cfg[k].get('sharks_da', []), random_index=i) for i, k in enumerate(_vis_bl)])
        MODREG36.write_builtin('weapons', [dict(id=o.get_name()[5:], name=o.get_editor_property('DisplayName'), short_name=o.get_editor_property('ShortName'), asset=o.get_path_name().split('.')[0]) for o in wl[:NWB]])
        MODREG36.write_builtin('sharks', [dict(id=n[5:], asset='%s/Data/%s' % (CORE, n)) for n in _bpool])
    except Exception:
        MODREG36.log('ERROR registry merge failed: ' + traceback.format_exc()); MOD_S = {}
    unreal.get_default_object(Dbp.generated_class()).set_editor_property('MPC', A(CORE + '/MPC_Water'))
    # ---- loadout screen data (scripts/ui.def, items with random:TRUE; tabs 0 weapons, 1 tanks, 2 suits, 3 fins)
    wn = [o.get_name() for o in wl]
    EQ = [  # (cat, key, icon, val, o2_modif, speed_modif, desc) - every eq_item of the original scripts/ui.def
        (0, 'DA_W_weapon00_co2stick', 'co2stick', 0, 0.0, 0.0, "Short range weapon which injects pressurized carbon dioxide under the shark's skin through its sharp needle tip.  It is fairly effective, however risk is high as you have to get very close to your target."),
        (0, 'DA_W_weapon01_bangstick', 'bangstick', 0, 0.0, 0.0, "Point-blank range weapon based on standard shotgun cartridges.  Very effective if you hit the animal in the critical zones, but having to get very close to the shark puts your life at great risk."),
        (0, 'DA_W_weapon02_bangstick2', 'bangstick2', 0, 0.0, 0.0, "Point-blank weapon based on magnum shotgun cartridges, further improvement is shorter reload times.  Extremely effective if you hit the in the critical spots, but having to get very close to the shark puts your life at great risk."),
        (0, 'DA_W_weapon03_bandspear', 'bandspear', 0, 0.0, 0.0, "Spear-throwing weapon, the shaft is propelled by stretched rubber band.  Speed at which the projectile is released not affected by depth.  Poisoned arrow."),
        (0, 'DA_W_weapon04_bandspear2', 'bandspear2', 0, 0.0, 0.0, "Rubber band based spear-throwing weapon with more power and longer range.  The poisoned arrows make it very effective."),
        (0, 'DA_W_weapon05_bandspear3', 'bandspear3', 0, 0.0, 0.0, "HIGHTECH_DESC"),
        (0, 'DA_W_weapon06_pistspear', 'pistspear', 0, 0.0, 0.0, "Piston based spear throwing weapon, the speed of the projectile is affected by depth.  Its poisoned arrow is strong enough for most medium sized sharks."),
        (0, 'DA_W_weapon07_pneuspear', 'pneuspear', 0, 0.0, 0.0, "Pneumatic spear-throwing weapon.  Projectile power is affected by water pressure rising with depth.  The arrows with very strong poison make it suitable even against large sharks."),
        (0, 'DA_W_weapon08_pneuspear2', 'pneuspear2', 0, 0.0, 0.0, "HEAVYPNEU_DESC"),
        (1, 'Standard Tank', 'tank1', 480, 0.0, 0.0, "Standard issue oxygen tank with 8 minutes of breathing time worth of oxygen"),
        (1, 'Improved Tank', 'tank2', 600, 0.0, 0.0, "Extra amount of oxygen for 10 minutes underwater, but this heavier tank slows down movement a little"),
        (1, 'Hightech Tank', 'tank3', 720, 0.0, 0.0, "Advanced materials allow for a total of 12 minutes spent underwater while bearing less weight - lets you swim faster"),
        (2, 'Standard Wetsuit', 'wetsuit1', 0, 0.0, 0.0, "Suitable for diving in relatively shallow and warmer waters"),
        (2, 'Improved Wetsuit', 'wetsuit2', 0, -0.1, 0.1, "More body cover means better thermal protection and reduced oxygen consumption, but slightly slower swimming"),
        (2, 'Drysuit', 'drysuit', 0, 0.2, 0.0, "Full body cover, suitable for diving in deeper and colder areas"),
        (3, 'Standard Fins', 'fins1', 0, 0.0, 0.0, "Normal quality durable diver fins"),
        (3, 'Improved Fins', 'fins2', 0, -0.1, 0.1, "Better shape of these fins allows for faster swimming, but you burn oxygen faster too!"),
        (3, 'Hightech Fins', 'fins3', 0, 0.05, 0.15, "Manufactured with special technology, these fins are the ultimate choice - you can swim faster with less effort")]
    _ud = open(SRC + 'ui.def', errors='ignore').read()
    def _desc(blk):
        m_ = re.search(r'def ' + blk + r':eq_weapon \{[^}]*?desc:"([^"]*)"', _ud, re.S); return m_.group(1) if m_ else ''
    EQ = [(a, b, c, d, e, f, _desc('weapon05') if g_ == 'HIGHTECH_DESC' else (_desc('weapon08') if g_ == 'HEAVYPNEU_DESC' else g_)) for a, b, c, d, e, f, g_ in EQ]
    MODREG36.write_builtin('equipment', [dict(id=b, category=['weapon', 'tank', 'suit', 'fins'][a], icon=c, oxygen_seconds=d, o2_modif=e, speed_modif=f, desc=g_) for a, b, c, d, e, f, g_ in EQ])   # fix36 mods
    _bic = {r_[1]: r_[2] for r_ in EQ}
    # R27: Original stock items ONLY — zero mod weapons, zero mod equipment (fins/suits/tanks/weapons)!
    AF = fnt['arial.font']
    def gw_(ch):
        rr = AF['glyphs'].get(str(ord(ch)))
        return (rr[2] - rr[0]) if rr else AF['meta']['width'] * 0.5
    def wrap(t, W=212.0, k=0.5, sp=2.0):
        out, cur = [], ''
        for w_ in t.split():
            cand = (cur + ' ' + w_).strip()
            if sum(gw_(c) * k + sp for c in cand) > W and cur: out.append(cur); cur = w_
            else: cur = cand
        if cur: out.append(cur)
        return '|'.join(out)
    ec, en, ed, ei, ev_, eo, es = [], [], [], [], [], [], []
    for cat_, key_, ic_, val_, o2_, sp_, ds_ in EQ:
        if cat_ == 0:
            wo = wl[wn.index(key_)]; val_ = wn.index(key_); nm_ = wo.get_editor_property('ShortName')
        else: nm_ = key_
        ec.append(cat_); en.append(nm_.upper()); ed.append(wrap(ds_)); ei.append(ut('icons', ic_)); ev_.append(val_); eo.append(o2_); es.append(sp_)
    slots = [-1] * 72; _pg = [1, 1, 1, 1]   # fix36 mods: 18 per tab (2 pages of 3x3)
    for c_ in range(4):
        _ci = [i for i, e in enumerate(EQ) if e[0] == c_]
        if len(_ci) > 18: MODREG36.log('ERROR equipment tab %d has %d items - only the first 18 are shown' % (c_, len(_ci)))
        for k_, i_ in enumerate(_ci[:18]): slots[c_ * 18 + k_] = i_
        _pg[c_] = 1 if len(_ci) <= 9 else 2
    cdo.set_editor_property('EqPages', _pg)
    cdo.set_editor_property('EqNameW', [_uil_split(n_, 161.0, 0.3, 1.0) for n_ in en]); log('uilayout EqNameW', [_uil_split(n_, 161.0, 0.3, 1.0) for n_ in en])   # UILAYOUT C2
    for n_, v_ in [('EqCat', ec), ('EqName', en), ('EqDesc', ed), ('EqIcon', ei), ('EqVal', ev_), ('EqO2', eo), ('EqSpd', es), ('EqSlot', slots),
                   ('EqSel', [3, 9, 12, 15])]:   # default loadout: band speargun, standard tank / wetsuit / fins
        cdo.set_editor_property(n_, v_)
    log('equip items', list(zip(en, ev_)), 'missing icons', [EQ[i][2] for i, t in enumerate(ei) if t is None])
    # ---- C1 career: mission table from the original scripts (core_build/src/career.json <- levels/career/build_career_data.py), gear rules (scripts/ui.def career:/bonus:), trigger volumes (world.scr avolume)
    try:
        CJ = [e_ for e_ in _j.load(open(SRC + 'career.json')) if e_.get('level') != 'SunkenCity']   # R24: hide Sunken City from Career (8 stock missions 0..7)
        CEQ = {'co2stick': (0, 0), 'pistspear': (0, 0), 'bangstick': (1, 0), 'bandspear': (2, 0), 'bandspear2': (3, 0), 'bangstick2': (5, 0), 'bandspear3': (7, 0), 'pneuspear': (99, 2), 'pneuspear2': (99, 5),
               'tank1': (0, 0), 'tank2': (99, 4), 'tank3': (6, 0), 'wetsuit1': (0, 0), 'wetsuit2': (99, 1), 'drysuit': (4, 0), 'fins1': (0, 0), 'fins2': (99, 3), 'fins3': (99, 6)}
        ecar_ = [CEQ[EQ[i][2]][0] if i < 18 else 99 for i in range(len(EQ))]   # fix36 mod items: Random mode only
        ebon_ = [(1 << (CEQ[EQ[i][2]][1] - 1)) if (i < 18 and CEQ[EQ[i][2]][1]) else 0 for i in range(len(EQ))]
        cdo.set_editor_property('EqCar', ecar_); cdo.set_editor_property('EqBonM', ebon_)
        LV16 = ['TahitiIsland', 'HawaiiWreck', 'RockGate', 'AfricaReef', 'CaribicReef', 'MontereyReef', 'PalauReef', 'CrackCanyon', 'AjantaTemple', 'AustraliaReef', 'CaliforniaBeach', 'CaribicWreck', 'CubaCaves', 'FloridaPlatform', 'Mystery', 'RhodosTemple']   # R24: 16 stock maps
        # avolume AABB centre + relpos, Prism3D -> UE (x, z, y) * 1.5; half extents = (max - min) * 0.75 (levels/career/CAREER_SPEC.md)
        VOL = {0: ((4764, -516, -204), (276, 228, 252), None, None), 1: ((-2130, 1320, -2808), (414, 216, 288), None, None), 2: ((-1380, -2022, -1452.5), (264, 282, 228.5), None, None),   # C1b: original box (-1380,-2022,-1359)/(264,282,135) extended down to the remake's chest/cup/coins (z -1621)

               3: ((1182, 616, -2786), (80, 148, 132), None, None),   # C1b: original box (1191,510,-750)/(51,42,66) extended to the remake's lowered Deathdiver (1182,616,-868); VOL3CW: z -816 -> -2786 (f28_deep -1950 + CWD diver -20; box -2918..-2654 covers diver -2902..-2799); VOL3CW2: y 582/114 -> 616/148 (box y 468..764) so the trigger reaches the crawlspace mouth (y~758, z~-2720) where the r34/hh55 diver stops at FMesh_B5_Ribs/FMesh_B5_Hull (cwdiver6 game probe)
 4: ((-1023, -1161, -652), (197.0, 182.0, 149.7), None, None),  # RHSEC: widen half-extents so all 10 SM_Vase01 (LIVE z +14..35cm) sit in bonus box (+50cm margin); center unchanged
               5: ((2520, 6828, -636), (144, 156, 180), (-588, 6096, 12), (180, 216, 276)), 6: (None, None, (3816, 13212, -5730), (96, 132, 66)), 7: (None, None, None, None),
               8: ((0, -5000, -5105), (330, 600, 220), None, None)}   # SC7U1: Sunken City secret box (layout centre z -5104.9), bonus only (Kind 0) -> CarBonM bit 64 (7bon) = Uber Fins
        def wrapp(t, W, k, sep='|', psep='|'):
            return psep.join(wrap(p_, W, k).replace('|', sep) for p_ in t.split('\n') if p_.strip())
        Z3 = unreal.Vector(0, 0, 0); bc_, be_ = [], []
        for i_ in range(8):   # R24: 8 stock career missions (SunkenCity hidden)
            b_, bx_, q_, qx_ = VOL[i_]
            for c_, x_ in ((b_, bx_), (q_, qx_)): bc_.append(unreal.Vector(*c_) if c_ else Z3); be_.append(unreal.Vector(*x_) if x_ else Z3)
        MTD = CORE + '/UI/mapicon'; mic_ = []
        for e_ in CJ:
            mp_ = '%s/T_MapIcon_%s' % (MTD, e_['level'])
            if not eal.does_asset_exist(mp_) and os.path.exists(SRC + 'mapicon/T_MapIcon_%s.png' % e_['level']):   # SC7U1: SunkenCity has no map icon art
                it_ = unreal.AssetImportTask(); it_.filename = SRC + 'mapicon/T_MapIcon_%s.png' % e_['level']; it_.destination_path = MTD; it_.destination_name = 'T_MapIcon_' + e_['level']
                it_.automated = True; it_.replace_existing = True; it_.save = False
                unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks([it_])
            t_ = unreal.load_asset(mp_) if eal.does_asset_exist(mp_) else None   # SC7U1
            if t_:
                t_.set_editor_property('mip_gen_settings', unreal.TextureMipGenSettings.TMGS_NO_MIPMAPS); t_.set_editor_property('lod_group', unreal.TextureGroup.TEXTUREGROUP_UI); eal.save_loaded_asset(t_)
            mic_.append(t_)
        for n_, v_ in [('CarMap', [LV16.index(e_['level']) for e_ in CJ]), ('CarKills', [int(e_['kills']) for e_ in CJ]), ('CarBoxC', bc_), ('CarBoxE', be_),
                       ('CarBonM', [(1 << (int(e_['bon_code'][0]) - 1)) if (e_['bon_code'] and VOL[e_['idx']][0]) else 0 for e_ in CJ]),
                       ('CarTitle', [e_['title'].replace('AUSTRAILIA', 'AUSTRALIA') for e_ in CJ]), ('CarTitleW', [_uil_split(e_['title'].replace('AUSTRAILIA', 'AUSTRALIA'), 192.0, 0.4, 2.0) for e_ in CJ]), ('CarDesc', [wrapp(e_['desc'], 284.0, 0.42) for e_ in CJ]), ('CarObj', [wrapp(e_['objectives'], 700.0, 0.5) for e_ in CJ]),
                       ('CarSucc', [wrapp(e_['brf_succ'], 470.0, 0.65, '\n', '\n') for e_ in CJ]), ('CarBonT', [wrapp(e_['bon_desc'], 470.0, 0.65, '\n', '\n') if VOL[e_['idx']][0] else '' for e_ in CJ]),
                       ('CarAch', [wrapp(e_['achievement'], 290.0, 0.38) for e_ in CJ]), ('CarIcon', mic_),
                       ('CarRwd', [ut('icons', e_['reward_icon']) if e_['reward_icon'] else None for e_ in CJ]), ('CarBIc', [ut('icons', e_['bonus_icon']) if e_['bonus_icon'] else None for e_ in CJ])]:
            cdo.set_editor_property(n_, v_)
        cdo.set_editor_property('StampTex', ut('ui2', 'stamp'))
        log('C1 career table', [(e_['idx'], e_['level'], e_['kills'], e_['bon_code']) for e_ in CJ], 'icons', [bool(t) for t in mic_], 'eqcar', ecar_[:18], 'eqbon', ebon_[:18])
    except Exception:
        log('C1 CAREER FAIL', traceback.format_exc())
    # live menu scene: maps/map_ui flyby mover waypoints (Prism3D Y-up units -> UE (x, z, y) * 1.5)
    _ws = open(SRC + 'map_ui_world.scr', errors='ignore').read()
    _mv = _ws[_ws.index('spawn mover'):]; _mv = _mv[:_mv.index('path:"maps/map_ui/flyby"')]
    _wp = [tuple(float(v) for v in m_.groups()) for m_ in re.finditer(r'waypoint:< *([-\d.]+) +([-\d.]+) +([-\d.]+) *>', _mv)]
    _P = [unreal.Vector(x * 1.5, z * 1.5, y * 1.5) for x, y, z in _wp]; _P.append(_P[0])
    _L = [0.0]
    for j_ in range(1, len(_P)): _L.append(_L[-1] + (_P[j_] - _P[j_ - 1]).length())
    cdo.set_editor_property('MenuP', _P); cdo.set_editor_property('MenuL', _L); cdo.set_editor_property('MenuTot', _L[-1])
    log('menu flyby', len(_wp), 'waypoints', round(_L[-1]), 'cm')
    # Sharkopaedia: ui.def fish00..07
    def _wrapw(t, W, k=0.5, sp=2.0):
        out, cur = [], ''
        for w_ in t.split():
            cand = (cur + ' ' + w_).strip()
            if sum(gw_(c) * k + sp for c in cand) > W and cur: out.append(cur); cur = w_
            else: cur = cand
        if cur: out.append(cur)
        return '|'.join(out)
    _pn, _pl, _pd, _pa, _ps = [], [], [], [], []
    _das = [str(a.asset_name) for a in unreal.AssetRegistryHelpers.get_asset_registry().get_assets_by_path(CORE + '/Data') if str(a.asset_name).startswith('DA_S_')]
    for i_ in range(8):
        m_ = re.search(r'def fish%02d:paedia_fish \{(.*?)\n\}' % i_, _ud, re.S); b_ = m_.group(1)
        f_ = lambda k: re.search(k + r':"?([^"\n]*)"?', b_).group(1)
        _pn.append(f_('name_eng').upper()); _pl.append(f_('name_lat')); _pd.append(_wrapw(f_('desc'), 740.0)); _pa.append(int(f_('aggressivity')))
        key_ = re.search(r'models/shark/(\w+)/', b_).group(1)
        cand = sorted([n for n in _das if key_ in n.lower()], key=len)
        da_ = None
        for n in cand:
            o_ = unreal.load_asset('%s/Data/%s' % (CORE, n))
            if o_ and o_.get_editor_property('SkMesh'): da_ = o_; break
        _ps.append(da_)
    # R27: Original stock sharks ONLY in Sharkopaedia (no mod sharks)!
    for n_, v_ in [('PaName', _pn), ('PaLat', _pl), ('PaDesc', _pd), ('PaAggr', _pa), ('PaSp', _ps)]: cdo.set_editor_property(n_, v_)
    for l_ in MODREG36._log: log('MODS ' + l_)
    log('MODS summary: %d mods, %d errors, random=%d equip=%d paedia=%d' % (len(REG36['mods']), len(REG36['errors']), len(cdo.get_editor_property('MapLevels')), len(EQ), len(_pn)))
    log('paedia', list(zip(_pn, [p.get_name() if p else None for p in _ps])))
    cdo.set_editor_property('CredTex', ut('menus', 'credits_strip')); cdo.set_editor_property('SelTex', ut('menus', 'mequip_sel'))
    spk = ['blue', 'bull', 'hammer', 'lemon', 'mako', 'mega', 'tiger', 'white', 'wtip']
    cdo.set_editor_property('SpKey', spk); cdo.set_editor_property('SpIcon', [ut('ui', 'i_' + k) for k in spk])
    log('species icons', [k for k in spk if ut('ui', 'i_' + k) is None])
    log('weapons order', [o.get_name() for o in wl])
    # ENH19 Enhanced game mode: HUD textures (Core/UI/enh, from levels\fidelity_ue\enh\tex), tool names / wrapped descriptions, GM tools class (staged BP_EnhTools)
    ROUND_BUB_DIR = (str(_CR_PROC / "round_bubbles").replace("\\", "/") + "/")   # R20: strictly 1:1 circular bubble overrides (sandbox)
    def _enhtex(n_, wrap_=False):
        p_ = '%s/UI/enh/T_enh_%s' % (CORE, n_)
        ov_ = ROUND_BUB_DIR + 'T_enh_' + n_ + '.png'
        src_ = ov_ if os.path.exists(ov_) else (ENH19_TEX + '%s.png' % n_)
        if os.path.exists(src_):   # NR71 sandbox: source art folder gone -> keep the existing asset
            it_ = unreal.AssetImportTask(); it_.filename = src_; it_.destination_path = CORE + '/UI/enh'; it_.destination_name = 'T_enh_' + n_
            it_.automated = True; it_.replace_existing = True; it_.save = False
            unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks([it_])
        t_ = unreal.load_asset(p_)
        if t_:
            t_.set_editor_property('mip_gen_settings', unreal.TextureMipGenSettings.TMGS_NO_MIPMAPS); t_.set_editor_property('lod_group', unreal.TextureGroup.TEXTUREGROUP_UI)
            if wrap_:
                t_.set_editor_property('address_x', unreal.TextureAddress.TA_WRAP); t_.set_editor_property('address_y', unreal.TextureAddress.TA_WRAP)
            eal.save_loaded_asset(t_)
        else: log('ENH19 TEX FAIL', n_)
        return t_
    for k_, n_ in (('EnhCellTex', 'cell'), ('EnhCellSel', 'cellsel'), ('EnhFrameTex', 'toolsframe'), ('EnhCapTex', 'toolscap'), ('EnhBgTex', 'bg')):
        cdo.set_editor_property(k_, _enhtex(n_))
    # R32 Native Frosted Ocean-Glass UI Kit (/Game/Shark/Core/UI/r32/T_R32_*, imported by @ui-artist's r32_import_ui_art.py)
    _r32_ui = {}
    for k32_, n32_ in (('R32PanelTex', 'T_R32_GlassPanel'), ('R32BtnTex', 'T_R32_GlassBtn'), ('R32BtnGoldTex', 'T_R32_GlassBtnGold'),
                       ('R32PillTex', 'T_R32_GlassPillSmall'), ('R32PlateTex', 'T_R32_NamePlate'), ('R32TipTex', 'T_R32_LoadTipGlass'), ('R32GlowTex', 'T_R32_LoadPromptGlow')):
        t32_ = unreal.load_asset(CORE + '/UI/r32/' + n32_)
        cdo.set_editor_property(k32_, t32_)
        _r32_ui[k32_] = bool(t32_)
    log('R32 ocean-glass UI kit bound', _r32_ui)
    cdo.set_editor_property('EnhBubTex', _enhtex('bubbles_ov', True))
    cdo.set_editor_property('EnhIcon', [_enhtex('icon_' + t_[0]) for t_ in ENH19_TOOLS]); cdo.set_editor_property('EnhName', [t_[1] for t_ in ENH19_TOOLS])
    cdo.set_editor_property('EnhDesc', [_wrapw(t_[2], 216.0) for t_ in ENH19_TOOLS])
    gcdo_ = unreal.get_default_object(GMbp.generated_class()); ecls_ = unreal.load_class(None, ENH19_CLS) if eal.does_asset_exist(ENH19_CLS.split('.')[0]) else None
    gcdo_.set_editor_property('EnhClass', ecls_)
    G35_CLS = '/Game/Shark/Test29/Fidelity/Enh/BP/BP_EnhBubble.BP_EnhBubble_C'   # GWGRAB35 grab bubbles (staged ENH19 bubble; None -> no bursts)
    gcdo_.set_editor_property('G35BubCls', unreal.load_class(None, G35_CLS) if eal.does_asset_exist(G35_CLS.split('.')[0]) else None); log('GWGRAB35 bubble class', str(gcdo_.get_editor_property('G35BubCls')))
    log('ENH19 tools class', ecls_.get_path_name() if ecls_ else None, 'tex', [str(cdo.get_editor_property(k_)) for k_ in ('EnhCellTex', 'EnhBgTex', 'EnhBubTex')], 'desc', list(cdo.get_editor_property('EnhDesc')))
    # GRAB29 overlay art: levels\fidelity_ue\grab29\tex\*.png -> /Game/Shark/Core/UI/grab29 (UI group, no mips); blood_stages NOT imported (on hold)
    try:
        def _g29tex(n_):
            ov_ = ROUND_BUB_DIR + n_ + '.png'
            f_ = ov_ if os.path.exists(ov_) else (GRAB29_TEX + n_ + '.png')
            if not os.path.exists(f_): log('GRAB29 TEX MISSING (kept existing asset)', f_); return unreal.load_asset('%s/UI/grab29/%s' % (CORE, n_))
            it_ = unreal.AssetImportTask(); it_.filename = f_; it_.destination_path = CORE + '/UI/grab29'; it_.destination_name = n_
            it_.automated = True; it_.replace_existing = True; it_.save = False
            unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks([it_])
            t_ = unreal.load_asset('%s/UI/grab29/%s' % (CORE, n_))
            if t_:
                t_.set_editor_property('mip_gen_settings', unreal.TextureMipGenSettings.TMGS_NO_MIPMAPS); t_.set_editor_property('lod_group', unreal.TextureGroup.TEXTUREGROUP_UI)
                eal.save_loaded_asset(t_)
            else: log('GRAB29 TEX FAIL', n_)
            return t_
        g29_ = (('G29Face', 'T_DiverScare'), ('G29FaceMeg', 'T_DiverScare_Meg'), ('G29Vig', 'T_GrabStart_RedVignette'), ('G29Flash', 'T_GrabStart_ImpactFlash_512'),
                ('G29Churn', 'T_GrabBubble_Churn_Flipbook8x8'), ('G29Foam', 'T_GrabBubble_FoamBurst_Flipbook4x4'), ('G29Gulp', 'T_GrabBubble_BigGulp_Variants2x2'))
        for k_, n_ in g29_: cdo.set_editor_property(k_, _g29tex(n_))
        GW35_TEX = (str(_CR_LV / 'fidelity_ue/gw_grab/tex').replace("\\", "/") + "/")   # GWGRAB35 HQ jumpscare art -> /Game/Shark/Core/UI/gw_grab35 (UI group, no mips)
        def _g35tex(n_):
            f_ = GW35_TEX + n_ + '.png'
            if not os.path.exists(f_): log('GWGRAB35 TEX MISSING (kept existing asset)', f_); return unreal.load_asset('%s/UI/gw_grab35/%s' % (CORE, n_))
            it_ = unreal.AssetImportTask(); it_.filename = f_; it_.destination_path = CORE + '/UI/gw_grab35'; it_.destination_name = n_
            it_.automated = True; it_.replace_existing = True; it_.save = False
            unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks([it_])
            t_ = unreal.load_asset('%s/UI/gw_grab35/%s' % (CORE, n_))
            if t_:
                t_.set_editor_property('mip_gen_settings', unreal.TextureMipGenSettings.TMGS_NO_MIPMAPS); t_.set_editor_property('lod_group', unreal.TextureGroup.TEXTUREGROUP_UI)
                eal.save_loaded_asset(t_)
            else: log('GWGRAB35 TEX FAIL', n_)
            return t_
        for k_, n_ in (('G35Face', 'T_DiverScare_HQ'), ('G35FaceMeg', 'T_DiverScare_Meg_HQ'), ('G35Vig', 'T_GrabStart_RedVignette_HQ')): cdo.set_editor_property(k_, _g35tex(n_))
        log('GWGRAB35 tex', [(k_, str(cdo.get_editor_property(k_))) for k_ in ('G35Face', 'G35FaceMeg', 'G35Vig')])
        log('GRAB29 tex', [(k_, str(cdo.get_editor_property(k_))) for k_, n_ in g29_])
    except Exception:
        log('GRAB29 TEX EXC', traceback.format_exc())
except Exception:
    log('DEFAULTS FAIL', traceback.format_exc())

# STEP 10 (2026-10-19): in-game tuning menu hook (F10, levels\wp\tuning\tune_boot.py) - idempotent, see core_build\tune_hook.py; hidden unless F10
try:
    try:
        import tune_hook; tune_hook.patch(Hbp, log)
    except ModuleNotFoundError:
        pass
except Exception:
    log('TUNE HOOK FAIL', traceback.format_exc())
# STEP14 (author): smaller diver collision - swimmer capsule r 34 / half-height 55 cm (engine default was 34 / 88), eye +31 (24 cm below the top)
try:
    cc14 = unreal.get_default_object(Dbp.generated_class()).get_editor_property('capsule_component')
    try: cc14.set_editor_property('capsule_half_height', 44.0); cc14.set_editor_property('capsule_radius', 24.0)
    except Exception: cc14.set_capsule_size(34.0, 55.0, False)
    log('STEP14 capsule r=%s hh=%s' % (cc14.get_unscaled_capsule_radius(), cc14.get_unscaled_capsule_half_height()))
except Exception:
    log('STEP14 CAPSULE FAIL', traceback.format_exc())
for b_ in (Hbp, GMbp, Dbp, DTbp, BRbp):
    eal.save_loaded_asset(b_)
open(str(_CR_LOGS / "s2.txt"), "w").write('\n'.join(dsl.LOG))
















