"""Voxel Studio 3.3 — Physics, Kinematics, Acting & Motion Accuracy Toolkit.

Implements:
- V3.1/V3.2: ballistic knockback, 3-beat anticipation/hitstop swings,
  foot-locked stride frequency, head-clearance IK, 3/4 combat camera,
  step-snapped cut guards, natural weapon stances, chopping IK, topple physics.
- V3.3 Upgrades:
  * Character micro-life: idle_life_tracks() (blinks, breathing, speech nods)
    and look_at_actor() (70/30 head + eye tracking).
  * Locomotion & Two-Handed IK: walk_path_tracks() (unwrapped shortest-arc
    facing, foot-locked step, accel/decel lean), clamp_arm_reach(), and
    two_hand_prop_ik().
  * Weight & Arcs: spring_settle() damped harmonic overshoot + curved arc
    three_beat_swing().
  * Wall-Aware & Bounce-Synced Physics: AABB wall ricochets, rot0 preservation,
    and bounce_times event lists on parabolic_knockback() and
    rigid_body_topple_sim().
  * Camera Polish: camera_shake_track(), handheld_drift(), dialogue_ots_camera().
"""
from __future__ import annotations

import math
import random
from typing import Any


def _wrap_pi(angle: float) -> float:
    return (angle + math.pi) % (2.0 * math.pi) - math.pi


def _unwrap_angle(prev: float, target: float) -> float:
    return prev + _wrap_pi(target - prev)


def _rotate_yxz(vec: tuple[float, float, float], rot: tuple[float, float, float]) -> tuple[float, float, float]:
    """Rotate vec by Euler angles (rx, ry, rz) in engine order: ry -> rx -> rz."""
    x, y, z = vec
    rx, ry, rz = rot
    # rz
    cz, sz = math.cos(rz), math.sin(rz)
    x, y = x * cz - y * sz, x * sz + y * cz
    # rx
    cx, sx = math.cos(rx), math.sin(rx)
    y, z = y * cx - z * sx, y * sx + z * cx
    # ry
    cy, sy = math.cos(ry), math.sin(ry)
    x, z = x * cy + z * sy, -x * sy + z * cy
    return x, y, z


def _resolve_aabb_collision(
    p: list[float],
    v: list[float],
    w: list[float],
    obstacles: list[dict[str, list[float]]] | None,
    restitution: float,
    radius: float = 0.22,
) -> bool:
    """Resolve sphere-vs-AABB ricochet against optional scene walls/pillars."""
    if not obstacles:
        return False
    hit = False
    for box in obstacles:
        bmin = box["min"]
        bmax = box["max"]
        cx = min(max(p[0], bmin[0]), bmax[0])
        cy = min(max(p[1], bmin[1]), bmax[1])
        cz = min(max(p[2], bmin[2]), bmax[2])
        dx, dy, dz = p[0] - cx, p[1] - cy, p[2] - cz
        dist_sq = dx * dx + dy * dy + dz * dz
        if dist_sq < radius * radius:
            hit = True
            # Push out along dominant penetration axis
            ax, ay, az = abs(dx), abs(dy), abs(dz)
            if ax >= ay and ax >= az:
                nx = 1.0 if dx >= 0 else -1.0
                p[0] = (bmax[0] + radius) if nx > 0 else (bmin[0] - radius)
                if v[0] * nx < 0:
                    v[0] = -v[0] * restitution
                    v[2] *= 0.72
            elif az >= ax and az >= ay:
                nz = 1.0 if dz >= 0 else -1.0
                p[2] = (bmax[2] + radius) if nz > 0 else (bmin[2] - radius)
                if v[2] * nz < 0:
                    v[2] = -v[2] * restitution
                    v[0] *= 0.72
            else:
                ny = 1.0 if dy >= 0 else -1.0
                p[1] = (bmax[1] + radius) if ny > 0 else (bmin[1] - radius)
                if v[1] * ny < 0:
                    v[1] = -v[1] * restitution
            w[0] *= 0.65
            w[1] *= 0.65
            w[2] *= 0.65
    return hit


def parabolic_knockback(
    start_pos: tuple[float, float, float],
    vel_xyz: tuple[float, float, float],
    t_start: float,
    duration: float = 1.1,
    steps: int = 8,
    gravity: float = 9.81,
    floor_y: float = 0.0,
    bounce: float = 0.25,
    spin_rate: float = 3.2,
    rot0: tuple[float, float, float] = (0.0, 0.0, 0.0),
    ang_vel_xyz: tuple[float, float, float] | None = None,
    obstacles: list[dict[str, list[float]]] | None = None,
    radius: float = 0.24,
) -> dict[str, Any]:
    """Generate physics-accurate ballistic launch/knockback pos & rot tracks
    with ground impact bounce, optional AABB wall ricochets, 3-axis tumble
    damping, and exact `bounce_times` for audio/VFX sync."""
    p = [float(start_pos[0]), float(start_pos[1]), float(start_pos[2])]
    v = [float(vel_xyz[0]), float(vel_xyz[1]), float(vel_xyz[2])]
    r = [float(rot0[0]), float(rot0[1]), float(rot0[2])]
    w = (
        [float(ang_vel_xyz[0]), float(ang_vel_xyz[1]), float(ang_vel_xyz[2])]
        if ang_vel_xyz is not None
        else [float(spin_rate), 0.0, 0.0]
    )
    pos_keys: list[list[Any]] = []
    rot_keys: list[list[Any]] = []
    bounce_times: list[float] = []

    dt_step = duration / max(1, steps)
    sub = 4
    h = dt_step / sub

    for i in range(steps + 1):
        t = round(t_start + i * dt_step, 3)
        pos_keys.append([t, [round(p[0], 3), round(max(floor_y, p[1]), 3), round(p[2], 3)]])
        rot_keys.append([t, [round(r[0], 3), round(r[1], 3), round(r[2], 3)]])
        if i == steps:
            break
        for s_idx in range(sub):
            t_sub = t_start + i * dt_step + (s_idx + 1) * h
            v[1] -= gravity * h
            p[0] += v[0] * h
            p[1] += v[1] * h
            p[2] += v[2] * h
            wall_hit = _resolve_aabb_collision(p, v, w, obstacles, max(0.35, bounce), radius)
            if wall_hit and (not bounce_times or t_sub - bounce_times[-1] > 0.06):
                bounce_times.append(round(t_sub, 3))
            if p[1] <= floor_y and v[1] < 0:
                p[1] = floor_y
                if abs(v[1]) > 0.45 and (not bounce_times or t_sub - bounce_times[-1] > 0.06):
                    bounce_times.append(round(t_sub, 3))
                v[1] = -v[1] * bounce
                v[0] *= 0.55
                v[2] *= 0.55
                w[0] *= 0.35
                w[1] *= 0.35
                w[2] *= 0.35
            r[0] += w[0] * h
            r[1] += w[1] * h
            r[2] += w[2] * h

    return {"pos": pos_keys, "rot": rot_keys, "bounce_times": bounce_times}


def spring_settle(
    t_start: float,
    start_val: float | tuple[float, ...] | list[float],
    target_val: float | tuple[float, ...] | list[float],
    duration: float = 0.45,
    freq: float = 3.2,
    damping: float = 5.5,
    steps: int = 8,
) -> list[list[Any]]:
    """Damped harmonic oscillator settle from start_val -> target_val.
    Supports both scalar values and 3D vectors (hand/weapon/lean follow-through)."""
    is_vec = isinstance(start_val, (list, tuple))
    s_vec = [float(c) for c in start_val] if is_vec else [float(start_val)]
    t_vec = [float(c) for c in target_val] if is_vec else [float(target_val)]
    omega = 2.0 * math.pi * freq
    out: list[list[Any]] = []
    for i in range(steps + 1):
        u = i / max(1, steps)
        t = round(t_start + u * duration, 3)
        if i == steps:
            env = 0.0
        else:
            env = math.exp(-damping * u * duration) * math.cos(omega * u * duration)
        vals = [round(tv + (sv - tv) * env, 4) for sv, tv in zip(s_vec, t_vec)]
        out.append([t, vals if is_vec else vals[0]])
    return out


def three_beat_swing(
    rest_xyz: tuple[float, float, float],
    windup_xyz: tuple[float, float, float],
    impact_xyz: tuple[float, float, float],
    follow_xyz: tuple[float, float, float],
    t_impact: float,
    anticipation_s: float = 0.22,
    hitstop_s: float = 0.06,
    follow_s: float = 0.28,
    arc_samples: int = 0,
    shoulder_xyz: tuple[float, float, float] = (0.28, 1.24, 0.0),
    spring_overshoot: float = 0.0,
) -> list[list[Any]]:
    """Build a 12-Principles 3-beat action curve:
    Anticipation (wind-up) -> (optional curved slash arc) -> Impact + Hitstop
    -> Follow-through (+ optional damped spring settle)."""
    t_rest = round(max(0.0, t_impact - anticipation_s - 0.14), 3)
    t_wind = round(max(0.0, t_impact - anticipation_s), 3)
    t_hit = round(t_impact, 3)
    t_hold = round(t_impact + hitstop_s, 3)
    t_follow = round(t_impact + hitstop_s + follow_s, 3)

    kfs: list[list[Any]] = [
        [t_rest, [round(v, 3) for v in rest_xyz]],
        [t_wind, [round(v, 3) for v in windup_xyz]],
    ]

    # V3.3: Optional shoulder-centered spherical/elliptical slash arc
    if arc_samples > 0:
        sx, sy, sz = shoulder_xyz
        w_vec = (windup_xyz[0] - sx, windup_xyz[1] - sy, windup_xyz[2] - sz)
        i_vec = (impact_xyz[0] - sx, impact_xyz[1] - sy, impact_xyz[2] - sz)
        rw = math.sqrt(sum(c * c for c in w_vec)) or 0.45
        ri = math.sqrt(sum(c * c for c in i_vec)) or 0.45
        for k in range(1, arc_samples + 1):
            # Ease-in acceleration toward impact
            u_lin = k / (arc_samples + 1)
            u = u_lin * u_lin * (1.4 - 0.4 * u_lin)
            lx = w_vec[0] * (1.0 - u) + i_vec[0] * u
            ly = w_vec[1] * (1.0 - u) + i_vec[1] * u
            lz = w_vec[2] * (1.0 - u) + i_vec[2] * u
            cur_r = math.sqrt(lx * lx + ly * ly + lz * lz) or 1e-4
            target_r = rw * (1.0 - u) + ri * u
            # Push slightly outward at mid-swing for wide sweeping arc
            scale = (target_r * (1.0 + 0.12 * math.sin(math.pi * u))) / cur_r
            pt = [round(sx + lx * scale, 3), round(sy + ly * scale, 3), round(sz + lz * scale, 3)]
            t_arc = round(t_wind + (t_hit - t_wind) * u_lin, 3)
            kfs.append([t_arc, pt])

    kfs.append([t_hit, [round(v, 3) for v in impact_xyz]])
    kfs.append([t_hold, [round(v, 3) for v in impact_xyz]])
    kfs.append([t_follow, [round(v, 3) for v in follow_xyz]])

    if spring_overshoot > 0.0:
        over_xyz = [
            follow_xyz[idx] + (follow_xyz[idx] - impact_xyz[idx]) * spring_overshoot
            for idx in range(3)
        ]
        settle = spring_settle(t_follow, over_xyz, follow_xyz, duration=0.32, freq=3.0, damping=6.0, steps=4)
        kfs.extend(settle[1:])

    return kfs


def compute_stride_track(
    pos_keyframes: list[list[Any]],
    stride_len: float = 0.72,
    min_speed: float = 0.15,
    max_amp: float = 0.92,
) -> list[list[Any]]:
    """Compute a foot-locked oscillating `step` track in [-max_amp, +max_amp]
    matching engine/rigs.hpp (`rx(0.52 * p.step * i)`), returning cleanly to
    0.0 whenever the actor stops so legs never windmill or float."""
    if not pos_keyframes:
        return []
    phase = 0.0
    out: list[list[Any]] = [[round(float(pos_keyframes[0][0]), 3), 0.0]]
    for prev, curr in zip(pos_keyframes, pos_keyframes[1:]):
        t0, p0 = float(prev[0]), prev[1]
        t1, p1 = float(curr[0]), curr[1]
        dt = max(1e-4, t1 - t0)
        dist_xz = math.hypot(float(p1[0]) - float(p0[0]), float(p1[2]) - float(p0[2]))
        speed = dist_xz / dt
        if speed >= min_speed:
            dphase = (dist_xz / max(0.2, stride_len)) * math.pi
            # Sub-sample at least 4 keys per half-stride so linear interp traces a smooth walk cycle
            sub = max(2, int(math.ceil(dphase / (math.pi * 0.35))))
            amp = min(max_amp, 0.55 + 0.22 * speed)
            for s in range(1, sub + 1):
                u = s / sub
                ts = round(t0 + dt * u, 3)
                ps = phase + dphase * u
                val = round(amp * math.sin(ps), 4)
                if ts > out[-1][0] + 0.001:
                    out.append([ts, val])
            phase += dphase
        else:
            # Smoothly plant both feet to neutral standing pose (step = 0.0)
            t_settle = round(min(t1, t0 + min(0.18, dt * 0.6)), 3)
            if t_settle > out[-1][0] + 0.001:
                out.append([t_settle, 0.0])
            if round(t1, 3) > out[-1][0] + 0.001:
                out.append([round(t1, 3), 0.0])
            phase = 0.0
    return out


def enforce_hand_clearance(
    hand_xyz: tuple[float, float, float],
    side: str = "right",
    head_y_threshold: float = 1.15,
    min_lateral_x: float = 0.38,
    min_forward_z: float = 0.28,
) -> list[float]:
    """Clamp raised IK hand targets outside the voxel head/ear bounding volume
    so held props (e.g., rusty_bell) never clip into the character's ear."""
    x, y, z = float(hand_xyz[0]), float(hand_xyz[1]), float(hand_xyz[2])
    if y >= head_y_threshold:
        sign = 1.0 if side == "right" else -1.0
        if abs(x) < min_lateral_x and z < min_forward_z:
            x = sign * min_lateral_x
    return [round(x, 3), round(y, 3), round(z, 3)]


def clamp_arm_reach(
    hand_xyz: tuple[float, float, float],
    side: str = "right",
    shoulder_xyz: tuple[float, float, float] | None = None,
    max_reach: float = 0.44,
) -> list[float]:
    """Clamp an IK hand target inside the character's anatomical shoulder reach
    sphere so arms never stretch or detach during wide swings."""
    if shoulder_xyz is None:
        shoulder_xyz = (0.28 if side == "right" else -0.28, 0.98, 0.0)
    dx = float(hand_xyz[0]) - shoulder_xyz[0]
    dy = float(hand_xyz[1]) - shoulder_xyz[1]
    dz = float(hand_xyz[2]) - shoulder_xyz[2]
    dist = math.sqrt(dx * dx + dy * dy + dz * dz)
    if dist > max_reach and dist > 1e-6:
        scale = max_reach / dist
        dx *= scale
        dy *= scale
        dz *= scale
    return [
        round(shoulder_xyz[0] + dx, 3),
        round(shoulder_xyz[1] + dy, 3),
        round(shoulder_xyz[2] + dz, 3),
    ]


def two_hand_prop_ik(
    primary_hand_xyz: tuple[float, float, float],
    prop_rot_xyz: tuple[float, float, float],
    offhand_local_offset: tuple[float, float, float] = (-0.02, -0.22, 0.04),
    side: str = "left",
    max_reach: float = 0.44,
) -> list[float]:
    """Compute the off-hand IK target locked to a two-handed weapon/bow shaft
    from the primary hand position and prop Euler rotation, clamped to arm reach
    and head clearance."""
    ox, oy, oz = _rotate_yxz(offhand_local_offset, prop_rot_xyz)
    raw = (
        float(primary_hand_xyz[0]) + ox,
        float(primary_hand_xyz[1]) + oy,
        float(primary_hand_xyz[2]) + oz,
    )
    clamped = clamp_arm_reach(raw, side=side, max_reach=max_reach)
    return enforce_hand_clearance((clamped[0], clamped[1], clamped[2]), side=side)


def walk_path_tracks(
    waypoints: list[tuple[float, ...]],
    stride_len: float = 0.72,
    min_speed: float = 0.15,
    accel_lean: bool = True,
    initial_ry: float | None = None,
) -> dict[str, list[list[Any]]]:
    """Generate synchronized `pos`, unwrapped shortest-arc `rot`, foot-locked
    `step`, and forward `lean` tracks from [(t, x, z), ...] or [(t, x, y, z), ...]."""
    if not waypoints:
        return {"pos": [], "rot": [], "step": [], "lean": []}

    norm_pts: list[tuple[float, float, float, float]] = []
    for wp in waypoints:
        if len(wp) == 3:
            norm_pts.append((float(wp[0]), float(wp[1]), 0.0, float(wp[2])))
        else:
            norm_pts.append((float(wp[0]), float(wp[1]), float(wp[2]), float(wp[3])))

    pos_kfs: list[list[Any]] = []
    rot_kfs: list[list[Any]] = []
    lean_kfs: list[list[Any]] = []

    cur_ry = float(initial_ry) if initial_ry is not None else 0.0
    if initial_ry is None and len(norm_pts) >= 2:
        dx0 = norm_pts[1][1] - norm_pts[0][1]
        dz0 = norm_pts[1][3] - norm_pts[0][3]
        if math.hypot(dx0, dz0) > 1e-4:
            cur_ry = math.atan2(dx0, dz0)

    for idx, (t, x, y, z) in enumerate(norm_pts):
        pos_kfs.append([round(t, 3), [round(x, 3), round(y, 3), round(z, 3)]])
        speed = 0.0
        if idx > 0:
            t0, x0, _, z0 = norm_pts[idx - 1]
            dx, dz = x - x0, z - z0
            dist = math.hypot(dx, dz)
            dt = max(1e-4, t - t0)
            speed = dist / dt
            if dist > 0.03:
                target_ry = math.atan2(dx, dz)
                cur_ry = _unwrap_angle(cur_ry, target_ry)
        elif len(norm_pts) >= 2:
            t1, x1, _, z1 = norm_pts[1]
            speed = math.hypot(x1 - x, z1 - z) / max(1e-4, t1 - t)

        rot_kfs.append([round(t, 3), [0.0, round(cur_ry, 4), 0.0]])
        lean_val = min(0.24, speed * 0.065) if (accel_lean and speed >= min_speed) else 0.0
        lean_kfs.append([round(t, 3), round(lean_val, 3)])

    step_kfs = compute_stride_track(pos_kfs, stride_len=stride_len, min_speed=min_speed)
    return {"pos": pos_kfs, "rot": rot_kfs, "step": step_kfs, "lean": lean_kfs}


def idle_life_tracks(
    t_start: float,
    t_end: float,
    speech_windows: list[tuple[float, float]] | None = None,
    shock_windows: list[tuple[float, float]] | None = None,
    seed: int = 42,
    breath_period: float = 3.1,
) -> dict[str, list[list[float]]]:
    """Generate subtle procedural micro-life tracks:
    - `closed`: natural randomized blinks (suppressed during shock_windows)
    - `lean` & `tilt`: gentle breathing and weight shift
    - `pitch` & `yaw`: speech-synced head nod accents during speech_windows."""
    rng = random.Random(seed)
    speech_windows = speech_windows or []
    shock_windows = shock_windows or []

    def _in_windows(t: float, wins: list[tuple[float, float]]) -> bool:
        return any(a <= t <= b for a, b in wins)

    # 1. Natural blinks every 2.8 - 4.6s
    closed_kfs: list[list[float]] = [[round(t_start, 3), 0.0]]
    tb = t_start + rng.uniform(1.2, 2.4)
    while tb < t_end - 0.25:
        if not _in_windows(tb, shock_windows):
            closed_kfs.append([round(tb - 0.04, 3), 0.0])
            closed_kfs.append([round(tb, 3), 1.0])
            closed_kfs.append([round(tb + 0.05, 3), 1.0])
            closed_kfs.append([round(tb + 0.12, 3), 0.0])
        tb += rng.uniform(2.8, 4.6)
    closed_kfs.append([round(t_end, 3), 0.0])

    # 2. Breathing lean/tilt + speech head nods sampled every 0.35s
    lean_kfs: list[list[float]] = []
    tilt_kfs: list[list[float]] = []
    pitch_kfs: list[list[float]] = []
    yaw_kfs: list[list[float]] = []
    step_dt = 0.35
    t = t_start
    n = 0
    while t <= t_end + 1e-6:
        phase = 2.0 * math.pi * (t - t_start) / max(0.8, breath_period)
        lean = 0.022 * math.sin(phase)
        tilt = 0.028 * math.sin(phase * 0.5 + 0.6)
        speaking = _in_windows(t, speech_windows)
        if speaking:
            pitch = 0.055 * math.sin(n * 1.9 + 0.3) - 0.02
            yaw = 0.045 * math.sin(n * 1.15)
        else:
            pitch = 0.014 * math.sin(phase + 0.4)
            yaw = 0.018 * math.sin(phase * 0.45)
        tr = round(min(t, t_end), 3)
        lean_kfs.append([tr, round(lean, 4)])
        tilt_kfs.append([tr, round(tilt, 4)])
        pitch_kfs.append([tr, round(pitch, 4)])
        yaw_kfs.append([tr, round(yaw, 4)])
        t += step_dt
        n += 1

    return {
        "closed": closed_kfs,
        "lean": lean_kfs,
        "tilt": tilt_kfs,
        "pitch": pitch_kfs,
        "yaw": yaw_kfs,
    }


def look_at_actor(
    observer_pos: tuple[float, float, float],
    observer_ry: float,
    target_pos: tuple[float, float, float],
    observer_eye_y: float = 1.42,
    target_eye_y: float = 1.42,
    max_yaw: float = 0.65,
    max_pitch: float = 0.40,
) -> dict[str, float]:
    """Compute anatomical head `yaw`, `pitch`, and eye `gaze` (~70% head / 30% eyes)
    for observer looking at target."""
    dx = float(target_pos[0]) - float(observer_pos[0])
    dy = (float(target_pos[1]) + target_eye_y) - (float(observer_pos[1]) + observer_eye_y)
    dz = float(target_pos[2]) - float(observer_pos[2])
    horiz = math.hypot(dx, dz) or 1e-4

    world_yaw = math.atan2(dx, dz)
    rel_yaw = _wrap_pi(world_yaw - observer_ry)
    head_yaw = max(-max_yaw, min(max_yaw, rel_yaw * 0.72))
    eye_gaze = max(-1.0, min(1.0, (rel_yaw - head_yaw) / 0.45))
    head_pitch = max(-max_pitch, min(max_pitch, math.atan2(dy, horiz) * 0.85))
    return {
        "yaw": round(head_yaw, 4),
        "pitch": round(head_pitch, 4),
        "gaze": round(eye_gaze, 4),
    }


def frame_combat_camera(
    attacker_pos: tuple[float, float, float],
    target_pos: tuple[float, float, float],
    dist: float = 4.8,
    height: float = 1.85,
    side: int = 1,
    subtitle_lift_y: float = 0.18,
) -> dict[str, list[float]]:
    """Compute a dynamic 3/4 profile combat camera that shows both combatants'
    faces/weapons (never back-of-head framing) and lifts aim above subtitles."""
    ax, ay, az = attacker_pos
    tx, ty, tz = target_pos
    mid_x = (ax + tx) * 0.5
    mid_y = (ay + ty) * 0.5 + 1.15 + subtitle_lift_y
    mid_z = (az + tz) * 0.5

    dx, dz = tx - ax, tz - az
    norm = math.hypot(dx, dz) or 1.0
    fx, fz = dx / norm, dz / norm
    px, pz = -fz * side, fx * side
    cam_x = mid_x + (px * 0.82 + fx * 0.57) * dist
    cam_z = mid_z + (pz * 0.82 + fz * 0.57) * dist
    cam_y = max(ay, ty) + height

    return {
        "pos": [round(cam_x, 3), round(cam_y, 3), round(cam_z, 3)],
        "look": [round(mid_x, 3), round(mid_y, 3), round(mid_z, 3)],
    }


def dialogue_ots_camera(
    speaker_pos: tuple[float, float, float],
    listener_pos: tuple[float, float, float],
    dist: float = 2.6,
    height: float = 1.52,
    side: int = 1,
    subtitle_lift_y: float = 0.14,
) -> dict[str, list[float]]:
    """Vertical 9:16 over-the-shoulder dialogue framing looking past listener
    toward speaker with subtitle headroom baked in."""
    sx, sy, sz = speaker_pos
    lx, ly, lz = listener_pos
    dx, dz = sx - lx, sz - lz
    norm = math.hypot(dx, dz) or 1.0
    fx, fz = dx / norm, dz / norm
    rx, rz = -fz * side, fx * side
    cam_x = lx - fx * (dist * 0.45) + rx * (dist * 0.34)
    cam_z = lz - fz * (dist * 0.45) + rz * (dist * 0.34)
    cam_y = ly + height
    look_x = sx * 0.82 + lx * 0.18
    look_y = sy + 1.32 + subtitle_lift_y
    look_z = sz * 0.82 + lz * 0.18
    return {
        "pos": [round(cam_x, 3), round(cam_y, 3), round(cam_z, 3)],
        "look": [round(look_x, 3), round(look_y, 3), round(look_z, 3)],
    }


def camera_shake_track(
    t_hit: float,
    base_pos: tuple[float, float, float],
    base_look: tuple[float, float, float],
    trauma: float = 0.22,
    duration: float = 0.45,
    freq: float = 18.0,
    fps: int = 30,
) -> dict[str, list[list[Any]]]:
    """Trauma-decayed impact camera shake synced to t_hit or bounce_times."""
    steps = max(4, int(round(duration * fps)))
    pos_kfs: list[list[Any]] = [[round(max(0.0, t_hit - 0.02), 3), [round(v, 3) for v in base_pos]]]
    look_kfs: list[list[Any]] = [[round(max(0.0, t_hit - 0.02), 3), [round(v, 3) for v in base_look]]]
    for i in range(steps + 1):
        u = i / steps
        t = round(t_hit + u * duration, 3)
        amp = trauma * ((1.0 - u) ** 2)
        ox = amp * math.sin(2.0 * math.pi * freq * u * duration)
        oy = amp * 0.78 * math.cos(2.0 * math.pi * freq * 1.27 * u * duration)
        oz = amp * 0.45 * math.sin(2.0 * math.pi * freq * 0.83 * u * duration + 1.1)
        pos_kfs.append([t, [round(base_pos[0] + ox, 3), round(base_pos[1] + oy, 3), round(base_pos[2] + oz, 3)]])
        look_kfs.append([t, [round(base_look[0] + ox * 0.55, 3), round(base_look[1] + oy * 0.55, 3), round(base_look[2], 3)]])
    return {"pos": pos_kfs, "look": look_kfs}


def handheld_drift(
    t_start: float,
    t_end: float,
    base_pos: tuple[float, float, float],
    base_look: tuple[float, float, float],
    amp: float = 0.035,
    period: float = 3.4,
    step: float = 0.25,
) -> dict[str, list[list[Any]]]:
    """Subtle cinematic handheld breathing drift for dialogue/close-up shots."""
    pos_kfs: list[list[Any]] = []
    look_kfs: list[list[Any]] = []
    t = t_start
    while t <= t_end + 1e-6:
        ph = 2.0 * math.pi * (t - t_start) / max(0.5, period)
        dx = amp * math.sin(ph)
        dy = amp * 0.72 * math.sin(ph * 0.63 + 1.1)
        dz = amp * 0.50 * math.cos(ph * 0.41)
        tr = round(min(t, t_end), 3)
        pos_kfs.append([tr, [round(base_pos[0] + dx, 4), round(base_pos[1] + dy, 4), round(base_pos[2] + dz, 4)]])
        look_kfs.append([tr, [round(base_look[0] + dx * 0.35, 4), round(base_look[1] + dy * 0.35, 4), round(base_look[2], 4)]])
        t += step
    return {"pos": pos_kfs, "look": look_kfs}


# --- Voxel Studio 3.2 Upgrades ---

def snap_at_cut(
    segments: list[tuple[float, list[float]]],
    duration: float,
    eps: float = 0.002,
) -> list[list[float]]:
    """Convert [(t_cut, [x, y, z]), ...] into step-snapped keyframes with ZERO mid-cut sliding."""
    if not segments:
        return [[0.0, 0.0, 0.0, 0.0], [duration, 0.0, 0.0, 0.0]]
    kfs: list[list[float]] = []
    for idx, (t_cut, val) in enumerate(segments):
        if idx == 0:
            kfs.append([round(t_cut, 4)] + [round(v, 4) for v in val])
        else:
            prev_val = segments[idx - 1][1]
            t_hold = max(kfs[-1][0] + 0.001, t_cut - eps)
            kfs.append([round(t_hold, 4)] + [round(v, 4) for v in prev_val])
            kfs.append([round(t_cut, 4)] + [round(v, 4) for v in val])
    if kfs[-1][0] < duration:
        kfs.append([round(duration, 4)] + kfs[-1][1:])
    return kfs


def handheld_weapon_stance(
    weapon_kind: str,
    t_start: float = 0.0,
    t_end: float = 10.0,
) -> list[list[float]]:
    """Return natural handheld weapon rotation keyframes (NEVER vertical trophy lifts)."""
    if weapon_kind == "infernal":
        return [
            [round(t_start, 3), 0.78, 0.25, -0.42],
            [round((t_start + t_end) * 0.5, 3), 0.88, 0.32, -0.36],
            [round(t_end, 3), 0.74, 0.22, -0.44],
        ]
    if weapon_kind == "dagger":
        return [
            [round(t_start, 3), 0.96, 0.18, -0.28],
            [round((t_start + t_end) * 0.5, 3), 1.08, 0.24, -0.22],
            [round(t_end, 3), 0.92, 0.16, -0.30],
        ]
    if weapon_kind == "frostbow":
        return [
            [round(t_start, 3), 0.06, -1.5708, -0.08],
            [round(t_end, 3), 0.06, -1.5708, -0.08],
        ]
    return [[round(t_start, 3), 0.65, 0.0, -0.2], [round(t_end, 3), 0.65, 0.0, -0.2]]


def chopping_cycle_ik(
    t_start: float,
    t_end: float,
    period: float = 1.35,
    rest_after: float | None = None,
) -> tuple[list[list[float]], list[list[float]]]:
    """Generate realistic overhead-raise -> strike -> rebound axe-chopping hand IK & axe pitch."""
    hand_kfs: list[list[float]] = []
    axe_kfs: list[list[float]] = []
    t = t_start
    while t < t_end - 0.1:
        t_raise = min(t_end, t + period * 0.42)
        t_hit = min(t_end, t + period * 0.62)
        t_rec = min(t_end, t + period * 0.96)
        hand_kfs.append([round(t, 3), 0.34, 1.04, 0.30])
        hand_kfs.append([round(t_raise, 3), 0.32, 1.46, 0.14])
        hand_kfs.append([round(t_hit, 3), 0.30, 0.86, 0.44])
        hand_kfs.append([round(t_rec, 3), 0.34, 1.02, 0.32])
        axe_kfs.append([round(t, 3), 0.15, 0.0, 0.0])
        axe_kfs.append([round(t_raise, 3), -0.95, 0.0, 0.0])
        axe_kfs.append([round(t_hit, 3), 0.85, 0.0, 0.0])
        axe_kfs.append([round(t_rec, 3), 0.22, 0.0, 0.0])
        t += period
    if rest_after is not None and rest_after > t_end:
        hand_kfs.append([round(t_end + 0.3, 3), 0.34, 0.96, 0.24])
        hand_kfs.append([round(rest_after, 3), 0.34, 0.96, 0.24])
        axe_kfs.append([round(t_end + 0.3, 3), 0.35, 0.0, 0.0])
        axe_kfs.append([round(rest_after, 3), 0.35, 0.0, 0.0])
    return hand_kfs, axe_kfs


def rigid_body_topple_sim(
    t_hit: float,
    pos0: list[float],
    vel0: list[float],
    ang_vel: list[float],
    floor_y: float,
    duration: float,
    g: float = 9.8,
    restitution: float = 0.28,
    dt: float = 0.08,
    rot0: list[float] | None = None,
    obstacles: list[dict[str, list[float]]] | None = None,
    radius: float = 0.20,
) -> dict[str, Any]:
    """Wall-aware ballistic rigid-body simulation with initial rotation `rot0`,
    bounce damping, and exact `bounce_times` for audio/VFX sync."""
    p = [float(c) for c in pos0]
    v = [float(c) for c in vel0]
    r = [float(c) for c in (rot0 or [0.0, 0.0, 0.0])]
    w = [float(c) for c in ang_vel]
    pos_kfs = [[0.0] + [round(c, 4) for c in p], [round(t_hit, 4)] + [round(c, 4) for c in p]]
    rot_kfs = [[0.0] + [round(c, 4) for c in r], [round(t_hit, 4)] + [round(c, 4) for c in r]]
    bounce_times: list[float] = []
    t = t_hit
    bounces = 0
    while t < min(duration, t_hit + 2.4):
        t = min(duration, t + dt)
        v[1] -= g * dt
        p[0] += v[0] * dt
        p[1] += v[1] * dt
        p[2] += v[2] * dt
        r[0] += w[0] * dt
        r[1] += w[1] * dt
        r[2] += w[2] * dt
        if _resolve_aabb_collision(p, v, w, obstacles, max(0.35, restitution), radius):
            if not bounce_times or t - bounce_times[-1] > 0.06:
                bounce_times.append(round(t, 4))
        if p[1] <= floor_y:
            p[1] = floor_y
            if abs(v[1]) > 0.35 and bounces < 2:
                if not bounce_times or t - bounce_times[-1] > 0.06:
                    bounce_times.append(round(t, 4))
                v[1] = -v[1] * restitution
                v[0] *= 0.58
                v[2] *= 0.58
                w = [c * 0.52 for c in w]
                bounces += 1
            else:
                if not bounce_times or t - bounce_times[-1] > 0.06:
                    bounce_times.append(round(t, 4))
                v = [0.0, 0.0, 0.0]
                w = [0.0, 0.0, 0.0]
                pos_kfs.append([round(t, 4)] + [round(c, 4) for c in p])
                rot_kfs.append([round(t, 4)] + [round(c, 4) for c in r])
                break
        pos_kfs.append([round(t, 4)] + [round(c, 4) for c in p])
        rot_kfs.append([round(t, 4)] + [round(c, 4) for c in r])
    if pos_kfs[-1][0] < duration:
        pos_kfs.append([round(duration, 4)] + pos_kfs[-1][1:])
        rot_kfs.append([round(duration, 4)] + rot_kfs[-1][1:])
    return {"pos": pos_kfs, "rot": rot_kfs, "bounce_times": bounce_times}


def rigid_body_topple_track(
    t_hit: float,
    pos0: list[float],
    vel0: list[float],
    ang_vel: list[float],
    floor_y: float,
    duration: float,
    g: float = 9.8,
    restitution: float = 0.28,
    dt: float = 0.08,
    rot0: list[float] | None = None,
    obstacles: list[dict[str, list[float]]] | None = None,
) -> tuple[list[list[float]], list[list[float]]]:
    """Backward-compatible wrapper returning (pos_kfs, rot_kfs) from rigid_body_topple_sim."""
    sim = rigid_body_topple_sim(
        t_hit=t_hit,
        pos0=pos0,
        vel0=vel0,
        ang_vel=ang_vel,
        floor_y=floor_y,
        duration=duration,
        g=g,
        restitution=restitution,
        dt=dt,
        rot0=rot0,
        obstacles=obstacles,
    )
    return sim["pos"], sim["rot"]
