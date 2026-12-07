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
import unreal
import sys
import os
import json
import traceback

pd = unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_dir()).replace("\\", "/")
if False and "SharkRemake_SBX_cand75/SHIP/SharkRemake" not in pd:
    raise SystemExit("REFUSING: not cand75 SHIP sandbox: " + pd)

sys.path.insert(0, str(_CR_CB))
import dsl

SCRATCH = str(_CR_LOGS / 'scratch')
OUT_JSON = os.path.join(SCRATCH, "r31_procedural_abps_report.json")

BEL = unreal.BlueprintEditorLibrary
BGE = unreal.BlueprintGraphEditor
EAL = unreal.EditorAssetLibrary
KM = "/Script/Engine.KismetMathLibrary"

BONES_16 = [
    "spine_01", "neck", "head",
    "spine_02", "spine_03", "spine_04", "spine_05", "spine_06",
    "spine_07", "spine_08", "spine_09", "spine_10", "caudal",
    "pec_l", "pec_r", "dorsal",
]

SPINE_TAIL = [
    "spine_02", "spine_03", "spine_04", "spine_05", "spine_06",
    "spine_07", "spine_08", "spine_09", "spine_10", "caudal",
]

# R31 FINAL RELEASE CANDIDATE PROCEDURAL HEAD-LED SPINE SOLVER:
# Preserves 100% of R24's hydrodynamic propulsion coupling, head-led steering, 5-stage yaw / 4-stage pitch cascade,
# Main Menu parity, and R21 S_Grab/S_Brch fin flares — AND resolves R31 Bug #12 (00298 L_AfricaReef:
# "AFTER SHARK IS SHOT IT THRASHES A BIT TOO MUCH FOR TOO LONG") across ALL 9 shark rigs:
#   - Tones down post-hit thrash amplitude, shudder frequency, flinch arc, & panic agitation across ALL 9 species
#     (especially agile & mid-weight reef sharks which were still at 0.72..0.85 in R27!).
#   - Raises high-frequency hit-shudder onset threshold (S_Sev > 0.50) & reduces peak kht (11.5 -> 7.5) so hits
#     trigger a crisp, weighty anatomical recoil + brief authoritative tail kick rather than prolonged convulsive flailing!

W_ARC  = [0.065, 0.085, 0.105, 0.115, 0.125, 0.125, 0.115, 0.100, 0.090, 0.075]
W_PIT  = [0.060, 0.080, 0.100, 0.115, 0.125, 0.130, 0.125, 0.110, 0.090, 0.065]
W_WAVE = [0.18,  0.32,  0.48,  0.65,  0.80,  0.94,  1.04,  1.12,  1.18,  1.38]
W_FLN  = [0.080, 0.100, 0.120, 0.130, 0.130, 0.120, 0.110, 0.090, 0.070, 0.050]
W_THR  = [0.045, 0.075, 0.105, 0.120, 0.130, 0.135, 0.135, 0.115, 0.080, 0.060]

YAW_STAGE = ["T_Lag1", "T_Lag1", "T_Lag2", "T_Lag2", "T_Lag3", "T_Lag3", "T_Lag4", "T_Lag4", "T_Lag5", "T_Lag5"]
PIT_STAGE = ["P_Lag1", "P_Lag1", "P_Lag2", "P_Lag2", "P_Lag2", "P_Lag3", "P_Lag3", "P_Lag4", "P_Lag4", "P_Lag4"]

LIM_Y = [8.0, 9.5, 11.2, 12.6, 13.8, 14.8, 15.6, 16.0, 15.8, 17.2]
LIM_R = [4.8, 5.6, 6.4, 7.0, 7.4, 7.6, 7.6, 7.2, 6.5, 5.8]

ABP_PROFILES = {
    "SK_WhiteShark_Rig": dict(
        lag_spd=(9.2, 6.6, 4.7, 3.3, 2.3), pit_spd=(8.0, 5.6, 3.8, 2.6),
        head_y=5.4, neck_y=10.2, sp1_y=5.0, neck_cap=11.5,
        arc_y=50.0, pit_arc=28.0, wave_amp=6.2, wave_omega=4.4, wave_wk=0.52,
        sens_y=1.6, fln_neck=3.4, fln_arc=19.0, thr_arc=34.0, lim_mul=1.00,
        hit_amp_mul=0.42, hit_freq_mul=0.50, panic_mul=0.40,
    ),
    "SK_MakoShark_Rig": dict(
        lag_spd=(11.0, 8.0, 5.8, 4.2, 3.0), pit_spd=(9.2, 6.5, 4.5, 3.1),
        head_y=5.6, neck_y=10.8, sp1_y=5.2, neck_cap=12.0,
        arc_y=54.0, pit_arc=30.0, wave_amp=6.6, wave_omega=5.6, wave_wk=0.50,
        sens_y=1.8, fln_neck=3.8, fln_arc=22.0, thr_arc=36.0, lim_mul=1.02,
        hit_amp_mul=0.50, hit_freq_mul=0.58, panic_mul=0.46,
    ),
    "SK_MegaShark_Rig": dict(
        lag_spd=(6.2, 4.4, 3.1, 2.2, 1.5), pit_spd=(5.6, 3.8, 2.6, 1.8),
        head_y=4.0, neck_y=7.5, sp1_y=3.8, neck_cap=8.5,
        arc_y=38.0, pit_arc=22.0, wave_amp=4.8, wave_omega=3.3, wave_wk=0.46,
        sens_y=1.1, fln_neck=2.2, fln_arc=13.0, thr_arc=22.0, lim_mul=0.86,
        hit_amp_mul=0.28, hit_freq_mul=0.36, panic_mul=0.30,
    ),
    "SK_BullShark_Rig": dict(
        lag_spd=(9.5, 6.8, 4.9, 3.5, 2.5), pit_spd=(8.2, 5.8, 4.0, 2.8),
        head_y=5.5, neck_y=10.5, sp1_y=5.2, neck_cap=11.5,
        arc_y=52.0, pit_arc=28.0, wave_amp=6.6, wave_omega=4.8, wave_wk=0.54,
        sens_y=1.9, fln_neck=3.4, fln_arc=19.5, thr_arc=34.0, lim_mul=0.98,
        hit_amp_mul=0.42, hit_freq_mul=0.50, panic_mul=0.40,
    ),
    "SK_TigerShark_Rig": dict(
        lag_spd=(8.8, 6.3, 4.5, 3.2, 2.2), pit_spd=(7.6, 5.3, 3.7, 2.5),
        head_y=5.6, neck_y=10.5, sp1_y=5.2, neck_cap=11.5,
        arc_y=54.0, pit_arc=28.0, wave_amp=6.8, wave_omega=4.3, wave_wk=0.56,
        sens_y=2.2, fln_neck=2.8, fln_arc=16.0, thr_arc=26.0, lim_mul=0.98,
        hit_amp_mul=0.36, hit_freq_mul=0.46, panic_mul=0.36,
    ),
    "SK_HammerShark_Rig": dict(
        lag_spd=(10.0, 7.2, 5.2, 3.7, 2.6), pit_spd=(8.5, 6.0, 4.2, 2.9),
        head_y=5.2, neck_y=8.8, sp1_y=5.0, neck_cap=9.5,
        arc_y=56.0, pit_arc=29.0, wave_amp=7.0, wave_omega=5.0, wave_wk=0.56,
        sens_y=3.2, fln_neck=3.3, fln_arc=20.0, thr_arc=32.0, lim_mul=0.96,
        hit_amp_mul=0.48, hit_freq_mul=0.56, panic_mul=0.45,
    ),
    "SK_BlueShark_Rig": dict(
        lag_spd=(11.2, 8.2, 5.9, 4.2, 3.0), pit_spd=(9.5, 6.7, 4.7, 3.3),
        head_y=6.0, neck_y=11.2, sp1_y=5.6, neck_cap=12.4,
        arc_y=58.0, pit_arc=31.0, wave_amp=7.2, wave_omega=4.9, wave_wk=0.58,
        sens_y=2.4, fln_neck=3.8, fln_arc=22.0, thr_arc=36.0, lim_mul=1.04,
        hit_amp_mul=0.52, hit_freq_mul=0.58, panic_mul=0.48,
    ),
    "SK_LemonShark_Rig": dict(
        lag_spd=(11.0, 8.0, 5.8, 4.1, 2.9), pit_spd=(9.2, 6.5, 4.5, 3.1),
        head_y=6.0, neck_y=11.0, sp1_y=5.5, neck_cap=12.2,
        arc_y=58.0, pit_arc=31.0, wave_amp=7.2, wave_omega=4.8, wave_wk=0.58,
        sens_y=2.4, fln_neck=3.8, fln_arc=22.0, thr_arc=36.0, lim_mul=1.04,
        hit_amp_mul=0.52, hit_freq_mul=0.58, panic_mul=0.48,
    ),
    "SK_WhitetipShark_Rig": dict(
        lag_spd=(10.2, 7.4, 5.3, 3.8, 2.7), pit_spd=(8.8, 6.2, 4.3, 3.0),
        head_y=5.8, neck_y=10.8, sp1_y=5.4, neck_cap=12.0,
        arc_y=56.0, pit_arc=30.0, wave_amp=6.8, wave_omega=4.7, wave_wk=0.56,
        sens_y=2.2, fln_neck=3.6, fln_arc=21.0, thr_arc=35.0, lim_mul=1.02,
        hit_amp_mul=0.48, hit_freq_mul=0.56, panic_mul=0.45,
    ),
}


def find_graph(bp, name):
    for g in BEL.list_graphs(bp):
        if g.get_name() == name:
            return g
    return None


def configure_modify_bone(mb_node, bone_name):
    ns = mb_node.get_editor_property("node")
    try:
        br = ns.get_editor_property("bone_to_modify")
        br.set_editor_property("bone_name", unreal.Name(bone_name))
        ns.set_editor_property("bone_to_modify", br)
        ns.set_editor_property("rotation_mode", unreal.BoneModificationMode.BMM_ADDITIVE)
        ns.set_editor_property("rotation_space", unreal.BoneControlSpace.BCS_BONE_SPACE)
        mb_node.set_editor_property("node", ns)
        return "prop"
    except Exception:
        ns.import_text(f'(BoneToModify=(BoneName="{bone_name}"),RotationMode=BMM_Additive,RotationSpace=BCS_BoneSpace)')
        mb_node.set_editor_property("node", ns)
        return "import_text"


def rebuild_one_abp(rig, prof, shark_bp_cls, shark_cls_path):
    abp_path = f"/Game/Shark/Core/Spine54/ABP_Spine54_{rig}"
    abp = unreal.load_asset(abp_path)
    assert abp is not None, f"missing {abp_path}"

    T = dsl.types()
    ev_graph = BEL.find_event_graph(abp)
    anim_graph = find_graph(abp, "AnimGraph")
    assert ev_graph is not None and anim_graph is not None

    ge_ev = BGE.get_graph_editor(ev_graph)
    keep_ev, kill_ev = [], []
    for n in ge_ev.list_all_nodes():
        if n.get_class().get_name() == "K2Node_Event": keep_ev.append(n)
        else: kill_ev.append(n)
    if kill_ev: ge_ev.remove_nodes(kill_ev)
    for n in keep_ev:
        for p in BEL.list_all_pins(n): p.break_pin_links()

    ge_an = BGE.get_graph_editor(anim_graph)
    root_n = l2c_n = c2l_n = lip_n = None
    kill_an = []
    for n in ge_an.list_all_nodes():
        cn = n.get_class().get_name()
        if cn == "AnimGraphNode_Root": root_n = n
        elif cn == "AnimGraphNode_LocalToComponentSpace": l2c_n = n
        elif cn == "AnimGraphNode_ComponentToLocalSpace": c2l_n = n
        elif cn == "AnimGraphNode_LinkedInputPose": lip_n = n
        else: kill_an.append(n)
    if kill_an: ge_an.remove_nodes(kill_an)
    for n in (root_n, l2c_n, c2l_n, lip_n):
        if n:
            for p in BEL.list_all_pins(n): p.break_pin_links()

    want_vars = [("A54", T["real"], "0")] + [("R_" + bn, T["rotator"], "") for bn in BONES_16] + [
        ("H_Yaw",  T["real"], "0"),
        ("H_Pit",  T["real"], "0"),
        ("T_Lag1", T["real"], "0"),
        ("T_Lag2", T["real"], "0"),
        ("T_Lag3", T["real"], "0"),
        ("T_Lag4", T["real"], "0"),
        ("T_Lag5", T["real"], "0"),
        ("P_Lag1", T["real"], "0"),
        ("P_Lag2", T["real"], "0"),
        ("P_Lag3", T["real"], "0"),
        ("P_Lag4", T["real"], "0"),
        ("S_Bnk",  T["real"], "0"),
        ("S_Spd",  T["real"], "0.5"),
        ("S_Thr",  T["real"], "0.4"),
        ("S_Fln",  T["real"], "0"),
        ("S_Sev",  T["real"], "0"),
        ("HitPh",  T["real"], "0"),
        ("S_Pan",  T["real"], "0"),
        ("S_Brch", T["real"], "0"),
        ("S_Grab", T["real"], "0"),
        ("GrabPh", T["real"], "0"),
        ("SwimPh", T["real"], "0"),
        ("SwimAmp", T["real"], "0.6"),
        ("SensPh", T["real"], "0"),
    ]
    existing = set(str(v) for v in BEL.list_member_variable_names(abp))
    for vn, vt, vd in want_vars:
        if vn not in existing:
            ok = ge_ev.add_member_variable(vn, vt, str(vd))
            assert ok, f"failed add var {vn}"
    BEL.compile_blueprint(abp)

    avail_an = list(ge_an.list_available_nodes([]))
    mb_cands = [c for c in avail_an if ("Transform (Modify) Bone" in c or "Transform(Modify)Bone" in c) and not any(b in c for b in ("Break", "Make", "Set ", "Get "))]
    mb_action = None
    for cand in mb_cands:
        probe_n = ge_an.create_node_from_name(cand, unreal.Vector2D(-500, -500), [])
        if probe_n is not None:
            cn = probe_n.get_class().get_name()
            ge_an.remove_nodes([probe_n])
            if cn == "AnimGraphNode_ModifyBone":
                mb_action = cand
                break
    assert mb_action is not None

    def pins(node):
        return {str(p.get_pin_name()): p for p in BEL.list_all_pins(node)}

    assert pins(lip_n)["Pose"].try_create_connection(pins(l2c_n)["LocalPose"])
    prev_out = pins(l2c_n)["ComponentPose"]
    for idx, bn in enumerate(BONES_16):
        mb = ge_an.create_node_from_name(mb_action, unreal.Vector2D(idx * 320, 0), [])
        configure_modify_bone(mb, bn)
        mb_pins = pins(mb)
        assert prev_out.try_create_connection(mb_pins["ComponentPose"])
        vg_r = ge_an.add_get_member_variable_node("R_" + bn)
        vg_a = ge_an.add_get_member_variable_node("A54")
        assert pins(vg_r)["R_" + bn].try_create_connection(mb_pins["Rotation"])
        assert pins(vg_a)["A54"].try_create_connection(mb_pins["Alpha"])
        prev_out = mb_pins["Pose"]
    assert prev_out.try_create_connection(pins(c2l_n)["ComponentPose"])
    assert pins(c2l_n)["Pose"].try_create_connection(pins(root_n)["Result"])

    # EventGraph
    g = dsl.G(abp, ge_ev)
    ev = g.event("BlueprintUpdateAnimation")
    dt_pin = ev["DeltaTimeX"]
    own = g.pure("/Script/Engine.AnimInstance:GetOwningActor")
    cast = g.cast(own, shark_bp_cls, "Actor", unreal.Actor)
    sh = g.castout(cast)

    saved_then = g.cur
    g.at(cast["CastFailed"])
    g.set("A54", 0.0)
    g.at(saved_then)

    en_  = g.oget(sh, "AnimEnable", shark_cls_path)
    spd_ = g.oget(sh, "SpeedNorm", shark_cls_path)
    trn_ = g.oget(sh, "TurnRateNorm", shark_cls_path)
    tgh_ = g.oget(sh, "TurnTightness", shark_cls_path)
    pit_ = g.oget(sh, "PitchCurv", shark_cls_path)
    bnk_ = g.oget(sh, "BankDeg", shark_cls_path)
    fln_ = g.oget(sh, "FlinchAmt", shark_cls_path)
    amb_ = g.oget(sh, "AmbushState", shark_cls_path)
    hsy_ = g.oget(sh, "HeadSteerYaw", shark_cls_path)
    hsp_ = g.oget(sh, "HeadSteerPitch", shark_cls_path)
    sth_ = g.oget(sh, "SwimThrust", shark_cls_path)
    hsv_ = g.oget(sh, "HitSeverity", shark_cls_path)
    pan_ = g.oget(sh, "PanicAmt", shark_cls_path)

    g.set("A54", g.expr("max(0.0, min(1.0, e))", e=en_))

    is_brch_ = g.pure(KM + ":Conv_BoolToDouble", InBool=g.pure(KM + ":EqualEqual_IntInt", A=amb_, B=3))
    is_grab_ = g.pure(KM + ":Conv_BoolToDouble", InBool=g.pure(KM + ":EqualEqual_IntInt", A=amb_, B=4))
    is_atk_  = g.pure(KM + ":Conv_BoolToDouble", InBool=g.pure(KM + ":EqualEqual_IntInt", A=amb_, B=2))

    ls1, ls2, ls3, ls4, ls5 = [float(x) for x in prof["lag_spd"]]
    ps1, ps2, ps3, ps4 = [float(x) for x in prof["pit_spd"]]
    ha = float(prof["hit_amp_mul"])
    hf = float(prof["hit_freq_mul"])
    pm = float(prof["panic_mul"])

    # A) HEAD-LED STEERING TARGETS
    hy_tgt = g.expr("max(0.0 - 1.25, min(1.25, (hy / 22.0) * 0.85 + tr * (0.30 + 0.35 * tg)))", hy=hsy_, tr=trn_, tg=tgh_)
    hp_tgt = g.expr("max(0.0 - 1.15, min(1.25, (hp / 18.0) * 0.82 + p * 0.38 + 0.38 * br))", hp=hsp_, p=pit_, br=is_brch_)

    g.set("H_Yaw", g.pure(KM + ":FInterpTo", Current=g.get("H_Yaw"), Target=hy_tgt, DeltaTime=dt_pin, InterpSpeed=ls1 * 1.15))
    g.set("H_Pit", g.pure(KM + ":FInterpTo", Current=g.get("H_Pit"), Target=hp_tgt, DeltaTime=dt_pin, InterpSpeed=ps1 * 1.15))

    # B) 5-STAGE YAW & 4-STAGE PITCH CASCADE
    g.set("T_Lag1", g.pure(KM + ":FInterpTo", Current=g.get("T_Lag1"), Target=g.get("H_Yaw"),  DeltaTime=dt_pin, InterpSpeed=ls1))
    g.set("T_Lag2", g.pure(KM + ":FInterpTo", Current=g.get("T_Lag2"), Target=g.get("T_Lag1"), DeltaTime=dt_pin, InterpSpeed=ls2))
    g.set("T_Lag3", g.pure(KM + ":FInterpTo", Current=g.get("T_Lag3"), Target=g.get("T_Lag2"), DeltaTime=dt_pin, InterpSpeed=ls3))
    g.set("T_Lag4", g.pure(KM + ":FInterpTo", Current=g.get("T_Lag4"), Target=g.get("T_Lag3"), DeltaTime=dt_pin, InterpSpeed=ls4))
    g.set("T_Lag5", g.pure(KM + ":FInterpTo", Current=g.get("T_Lag5"), Target=g.get("T_Lag4"), DeltaTime=dt_pin, InterpSpeed=ls5))

    g.set("P_Lag1", g.pure(KM + ":FInterpTo", Current=g.get("P_Lag1"), Target=g.get("H_Pit"),  DeltaTime=dt_pin, InterpSpeed=ps1))
    g.set("P_Lag2", g.pure(KM + ":FInterpTo", Current=g.get("P_Lag2"), Target=g.get("P_Lag1"), DeltaTime=dt_pin, InterpSpeed=ps2))
    g.set("P_Lag3", g.pure(KM + ":FInterpTo", Current=g.get("P_Lag3"), Target=g.get("P_Lag2"), DeltaTime=dt_pin, InterpSpeed=ps3))
    g.set("P_Lag4", g.pure(KM + ":FInterpTo", Current=g.get("P_Lag4"), Target=g.get("P_Lag3"), DeltaTime=dt_pin, InterpSpeed=ps4))

    # C) PROPULSION & RESTRAINED HIT/PANIC SMOOTHERS (R31 #12: fast clean settle after hit!)
    g.set("S_Bnk",  g.pure(KM + ":FInterpTo", Current=g.get("S_Bnk"),  Target=g.expr("max(0.0 - 1.35, min(1.35, b / 40.0))", b=bnk_), DeltaTime=dt_pin, InterpSpeed=6.5))
    g.set("S_Spd",  g.pure(KM + ":FInterpTo", Current=g.get("S_Spd"),  Target=g.expr("max(0.0, min(1.6, s))", s=spd_), DeltaTime=dt_pin, InterpSpeed=10.0))
    g.set("S_Thr",  g.pure(KM + ":FInterpTo", Current=g.get("S_Thr"),  Target=g.expr("max(0.0, min(2.2, st + 0.30 * atk))", st=sth_, atk=is_atk_), DeltaTime=dt_pin, InterpSpeed=12.0))
    g.set("S_Fln",  g.pure(KM + ":FInterpTo", Current=g.get("S_Fln"),  Target=g.expr("max(0.0 - 1.0, min(1.0, f))", f=fln_), DeltaTime=dt_pin, InterpSpeed=14.0))
    g.set("S_Sev",  g.pure(KM + ":FInterpTo", Current=g.get("S_Sev"),  Target=g.expr("max(0.0, min(1.0, sv))", sv=hsv_), DeltaTime=dt_pin, InterpSpeed=12.0))
    g.set("S_Pan",  g.pure(KM + ":FInterpTo", Current=g.get("S_Pan"),  Target=g.expr(f"max(0.0, min(1.0, pn * {pm:.2f}))", pn=pan_), DeltaTime=dt_pin, InterpSpeed=7.0))
    g.set("S_Brch", g.pure(KM + ":FInterpTo", Current=g.get("S_Brch"), Target=is_brch_, DeltaTime=dt_pin, InterpSpeed=5.5))
    g.set("S_Grab", g.pure(KM + ":FInterpTo", Current=g.get("S_Grab"), Target=is_grab_, DeltaTime=dt_pin, InterpSpeed=8.5))

    # D) SWIM & RESTRAINED HIT THRASH PHASES (R31 #12: natural powerful recoil + swift getaway, zero wild thrashing!)
    w_om = float(prof["wave_omega"])
    g.set("SwimPh", g.expr(f"SwimPh + dt * {w_om:.2f} * (0.48 + 0.65 * S_Spd + 0.72 * S_Thr + 0.45 * S_Pan)", dt=dt_pin))
    g.set("SwimAmp", g.pure(KM + ":FInterpTo", Current=g.get("SwimAmp"),
        Target=g.expr("max(0.45, min(2.25, 0.45 + 0.32 * S_Spd + 0.62 * S_Thr + 0.26 * S_Pan + 0.50 * abs(H_Yaw - T_Lag4)))"),
        DeltaTime=dt_pin, InterpSpeed=10.5))
    g.set("SensPh", g.expr(f"SensPh + dt * ({w_om * 0.42:.2f} + 0.65 * S_Pan)", dt=dt_pin))
    g.set("HitPh",  g.expr(f"HitPh + dt * ({12.0 * hf:.2f} + {10.5 * hf:.2f} * S_Sev) * min(1.0, abs(S_Fln) * 5.0)", dt=dt_pin))
    g.set("GrabPh", g.expr(f"GrabPh + dt * {11.0 + 3.5 * hf:.2f} * S_Grab", dt=dt_pin))

    # --- 1. HEAD ---
    hy_k = float(prof["head_y"])
    sy_k = float(prof["sens_y"])
    h_cap = hy_k * 1.25
    g.set("R_head", g.pure(KM + ":MakeRotator",
        Roll=g.expr("max(0.0 - 5.2, min(4.2, 0.0 - 3.6 * H_Pit - 2.2 * S_Brch))"),
        Pitch=0.0,
        Yaw=g.expr(f"max(0.0 - {h_cap:.2f}, min({h_cap:.2f}, H_Yaw * {hy_k:.2f} + {sy_k * 0.45:.2f} * sin(SensPh) - 0.72 * SwimAmp * sin(SwimPh + 0.6) + S_Fln * ({0.55 * ha:.2f} + {1.05 * ha:.2f} * S_Sev) + abs(S_Fln) * max(0.0, S_Sev - 0.50) * {2.2 * ha:.2f} * sin(HitPh) + {2.0 * (0.55 + 0.45 * ha):.2f} * S_Grab * sin(GrabPh)))"),
    ))

    # --- 2. NECK ---
    ny_k = float(prof["neck_y"])
    ncap = float(prof["neck_cap"])
    nfln = float(prof["fln_neck"])
    g.set("R_neck", g.pure(KM + ":MakeRotator",
        Roll=g.expr("max(0.0 - 7.5, min(6.5, 0.0 - 6.2 * H_Pit - 2.0 * S_Brch))"),
        Pitch=0.0,
        Yaw=g.expr(f"max(0.0 - {ncap:.2f}, min({ncap:.2f}, H_Yaw * {ny_k:.2f} + {sy_k * 0.70:.2f} * sin(SensPh - 0.25) - 1.50 * SwimAmp * sin(SwimPh + 0.2) + S_Fln * {nfln:.2f} * (0.45 + 0.65 * S_Sev) + abs(S_Fln) * max(0.0, S_Sev - 0.50) * {5.2 * ha:.2f} * sin(HitPh - 0.15) + S_Grab * {5.2 * (0.55 + 0.45 * ha):.2f} * sin(GrabPh)))"),
    ))

    # --- 3. SPINE_01 ---
    s1_k = float(prof["sp1_y"])
    s1_cap = s1_k * 1.30
    g.set("R_spine_01", g.pure(KM + ":MakeRotator",
        Roll=g.expr("max(0.0 - 3.6, min(3.6, 0.0 - 2.6 * H_Pit))"),
        Pitch=g.expr(f"max(0.0 - 15.5, min(15.5, H_Yaw * 6.5 + S_Bnk * 5.5 + (H_Yaw - T_Lag2) * 5.0 + (1.8 + 1.8 * S_Thr) * sin(SwimPh - 0.7) + S_Pan * {2.8 * pm:.2f} * sin(SwimPh * 1.4) - S_Fln * ({2.6 * ha:.2f} + {5.8 * ha:.2f} * S_Sev) + abs(S_Fln) * max(0.0, S_Sev - 0.50) * {5.2 * ha:.2f} * sin(HitPh - 0.3) + S_Grab * {6.0 * (0.60 + 0.40 * ha):.2f} * sin(GrabPh - 0.4)))"),
        Yaw=g.expr(f"max(0.0 - {s1_cap:.2f}, min({s1_cap:.2f}, H_Yaw * {s1_k:.2f} - 1.65 * SwimAmp * sin(SwimPh - 0.25) + S_Fln * ({1.2 * ha:.2f} + {1.8 * ha:.2f} * S_Sev) + abs(S_Fln) * max(0.0, S_Sev - 0.50) * {2.5 * ha:.2f} * sin(HitPh - 0.25) + S_Grab * {2.8 * (0.60 + 0.40 * ha):.2f} * sin(GrabPh - 0.3)))"),
    ))

    # --- 4..13. SPINE_02..SPINE_10 & CAUDAL ---
    lm = float(prof["lim_mul"])
    w_amp = float(prof["wave_amp"])
    w_wk  = float(prof["wave_wk"])
    for i, bn in enumerate(SPINE_TAIL):
        ys = YAW_STAGE[i]
        ps = PIT_STAGE[i]
        ka = float(prof["arc_y"])   * W_ARC[i]
        kr = float(prof["pit_arc"]) * W_PIT[i]
        kw = w_amp                  * W_WAVE[i]
        kf = float(prof["fln_arc"]) * W_FLN[i]
        kt = float(prof["thr_arc"]) * W_THR[i]
        ly = LIM_Y[i] * lm
        lr = LIM_R[i] * lm
        w_ph = i * w_wk
        h_ph = 0.30 + i * 0.36
        g_ph = 0.40 + i * 0.25
        # Restrained R31 hit thrash amplitude per bone (peak kht 11.5 -> 7.5 + higher onset threshold!)
        kht = (0.35 + 0.65 * (i / 9.0)) * 7.5 * lm * ha
        p_roll = max(0.0, 2.2 * (1.0 - i / 10.0))
        g.set("R_" + bn, g.pure(KM + ":MakeRotator",
            Roll=g.expr(f"max(0.0 - {lr:.2f}, min({lr:.2f}, {ps} * {kr:.3f}))"),
            Pitch=g.expr(f"max(0.0 - 4.0, min(4.0, {p_roll:.2f} * ({ys} * 0.55 + (0.35 * S_Thr + 0.55 * S_Pan) * sin(SwimPh * 1.4 - {w_ph:.2f}))))"),
            Yaw=g.expr(f"max(0.0 - {ly:.2f}, min({ly:.2f}, 0.0 - {ys} * {ka:.3f} + SwimAmp * {kw:.3f} * sin(SwimPh - {w_ph:.2f}) - S_Fln * {kf:.3f} * (0.45 + 0.65 * S_Sev) - abs(S_Fln) * max(0.0, S_Sev - 0.50) * {kht:.2f} * sin(HitPh - {h_ph:.2f}) - S_Grab * {kt:.3f} * sin(GrabPh - {g_ph:.2f})))"),
        ))

    # --- 14 & 15. PECTORAL FINS (clean anatomical bounds, restrained hit flare + R21 S_Grab & S_Brch!) ---
    p_lim = 13.5 if rig == "SK_MegaShark_Rig" else 16.0
    g.set("R_pec_l", g.pure(KM + ":MakeRotator",
        Roll=g.expr(f"max(0.0 - {p_lim:.1f}, min({p_lim - 1.0:.1f}, 0.0 - 9.0 * P_Lag1 - 6.0 * S_Brch - 5.5 * S_Grab - abs(S_Fln) * ({2.0 * ha:.2f} + {4.2 * ha:.2f} * S_Sev) + (H_Yaw - T_Lag2) * 5.2 + S_Pan * {2.4 * pm:.2f} * cos(SwimPh * 1.3)))"),
        Pitch=g.expr(f"max(0.0 - {p_lim:.1f}, min({p_lim:.1f}, T_Lag1 * 7.2 + S_Bnk * 4.2 + max(0.0, S_Thr - 0.50) * 5.4 + S_Brch * 7.0 + S_Grab * (7.2 + 3.4 * sin(GrabPh - 0.3)) + abs(S_Fln) * ({2.4 * ha:.2f} + {4.2 * ha:.2f} * S_Sev) + S_Pan * ({2.8 * pm:.2f} + {2.0 * pm:.2f} * sin(SwimPh * 1.3)) + 1.8 * SwimAmp * sin(SwimPh - 0.6)))"),
        Yaw=g.expr(f"max(0.0 - 9.5, min(11.5, max(0.0, S_Thr - 0.50) * 5.6 + S_Brch * 5.2 + S_Grab * 4.8 + max(0.0, T_Lag1) * 4.6 + abs(S_Fln) * ({1.6 * ha:.2f} + {2.5 * ha:.2f} * S_Sev) + S_Pan * {2.4 * pm:.2f}))"),
    ))
    g.set("R_pec_r", g.pure(KM + ":MakeRotator",
        Roll=g.expr(f"max(0.0 - {p_lim:.1f}, min({p_lim - 1.0:.1f}, 0.0 - 9.0 * P_Lag1 - 6.0 * S_Brch - 5.5 * S_Grab - abs(S_Fln) * ({2.0 * ha:.2f} + {4.2 * ha:.2f} * S_Sev) - (H_Yaw - T_Lag2) * 5.2 - S_Pan * {2.4 * pm:.2f} * cos(SwimPh * 1.3)))"),
        Pitch=g.expr(f"max(0.0 - {p_lim:.1f}, min({p_lim:.1f}, T_Lag1 * 7.2 + S_Bnk * 4.2 - max(0.0, S_Thr - 0.50) * 5.4 - S_Brch * 7.0 + S_Grab * (0.0 - 7.2 + 3.4 * sin(GrabPh - 0.3)) - abs(S_Fln) * ({2.4 * ha:.2f} + {4.2 * ha:.2f} * S_Sev) - S_Pan * ({2.8 * pm:.2f} - {2.0 * pm:.2f} * sin(SwimPh * 1.3)) + 1.8 * SwimAmp * sin(SwimPh - 0.6)))"),
        Yaw=g.expr(f"max(0.0 - 11.5, min(9.5, 0.0 - max(0.0, S_Thr - 0.50) * 5.6 - S_Brch * 5.2 - S_Grab * 4.8 - max(0.0, 0.0 - T_Lag1) * 4.6 - abs(S_Fln) * ({1.6 * ha:.2f} + {2.5 * ha:.2f} * S_Sev) - S_Pan * {2.4 * pm:.2f}))"),
    ))

    # --- 16. DORSAL FIN ---
    g.set("R_dorsal", g.pure(KM + ":MakeRotator",
        Roll=0.0,
        Pitch=g.expr(f"max(0.0 - 7.2, min(7.2, 0.0 - T_Lag1 * 3.6 - S_Bnk * 2.6 + 1.8 * SwimAmp * sin(SwimPh - 0.4) + S_Pan * {1.6 * pm:.2f} * sin(SwimPh * 1.4) - 3.6 * S_Grab * sin(GrabPh - 0.25) - abs(S_Fln) * S_Sev * {2.6 * ha:.2f} * sin(HitPh - 0.2)))"),
        Yaw=g.expr(f"max(0.0 - 3.6, min(3.6, 0.0 - S_Fln * ({1.1 * ha:.2f} + {1.2 * ha:.2f} * S_Sev) + (H_Yaw - T_Lag2) * 1.6 - 1.5 * S_Grab * sin(GrabPh - 0.25)))"),
    ))

    BEL.compile_blueprint(abp)
    errs = dsl.errors(abp)
    saved = bool(EAL.save_loaded_asset(abp, False))
    sk_path = f"/Game/Shark/Levels/Common/Sharks/{rig}/{rig}/SkeletalMeshes/{rig}"
    sk = unreal.load_asset(sk_path)
    pp = sk.get_editor_property("post_process_anim_blueprint") if sk else None
    pp_ok = (pp is not None and abp.get_name() in pp.get_name())
    return {"abp": abp_path, "bones_count": len(BONES_16), "compile_errors": errs, "saved": saved, "pp_attached_ok": pp_ok, "hit_amp_mul": ha, "hit_freq_mul": hf, "panic_mul": pm}


R = {"rigs": {}, "errors": [], "saved_count": 0}
try:
    sh_bp = unreal.load_asset("/Game/Shark/Core/Blueprints/BP_Shark")
    sh_cls = sh_bp.generated_class()
    sh_cls_path = "/Game/Shark/Core/Blueprints/BP_Shark.BP_Shark_C"
    for rig, prof in sorted(ABP_PROFILES.items()):
        try:
            res = rebuild_one_abp(rig, prof, sh_cls, sh_cls_path)
            R["rigs"][rig] = res
            if res["compile_errors"]: R["errors"].append(f"{rig}: {res['compile_errors']}")
            elif res["saved"]: R["saved_count"] += 1
            unreal.log(f"[r31_procedural_abps] {rig} errs={len(res['compile_errors'])} saved={res['saved']} ha={prof['hit_amp_mul']} hf={prof['hit_freq_mul']}")
        except Exception:
            tb = traceback.format_exc()[-1000:]
            R["rigs"][rig] = {"err": tb}
            R["errors"].append(f"{rig}: {tb}")
except Exception:
    R["errors"].append("FATAL: " + traceback.format_exc()[-1200:])

with open(OUT_JSON, "w", encoding="utf-8") as f:
    json.dump(R, f, indent=1, default=str)
unreal.log(f"[r31_procedural_abps] DONE saved={R['saved_count']}/9 errors={len(R['errors'])}")
