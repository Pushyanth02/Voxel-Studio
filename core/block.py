"""Flat garment and face tiles on a 32-unit articulated body."""

from .parts import axis_y
from .rig import SIDES, N, Y, dimensions, unit
from .store import need

# Skin, hair, eye, top, second fabric, trousers, shoes, sleeve length, fringe.
LOOKS = {
    "denim": (0xE8A461, 0x20232D, 0x30201C, 0x79AC24, 0x2558A8, 0x295FAE, 0xEDE0C0, 5, "33222223"),
    "plum": (0xC5854C, 0xFFDA7A, 0x366156, 0x482247, 0xA55883, 0x201C32, 0xBA3C48, 8, "34432223"),
    "honey": (0x784536, 0x321C2B, 0x30202A, 0xE89A0A, 0xFFCF40, 0xB64048, 0x382339, 7, "33222344"),
    "lagoon": (0xA56745, 0x38211D, 0x3E4167, 0x10BDB0, 0x137583, 0x4831A5, 0x677489, 4, "32222223"),
    "fern": (0xFFD5A0, 0xE79027, 0x476035, 0x8ABB53, 0x33533C, 0x854332, 0x333045, 4, "33212344"),
    "poppy": (0x8C4F32, 0x251B1B, 0x30201D, 0xD62B45, 0xFFF2DA, 0xD4AF82, 0x271F22, 4, "32222223"),
    "frost": (0xC27B55, 0x905994, 0x442834, 0x9DCACC, 0x263447, 0x40233E, 0x171A2B, 8, "33222333"),
    "amber": (0xE8A07E, 0x9F4223, 0x49392B, 0xF6BF43, 0x9E4326, 0x125768, 0x2B2023, 3, "44322112"),
    "grove": (0xAD6743, 0x2D191D, 0x45251C, 0xBA3422, 0x591E20, 0x178055, 0x603227, 7, "32222234"),
    "guard": (0xA96442, 0x251A21, 0x432226, 0x116565, 0xE4AB48, 0x292A48, 0x613A2C, 9, "33222223"),
    "scout": (0xF2AD7A, 0x251C2D, 0x49303A, 0x2759C0, 0xF63917, 0x332642, 0x622F2F, 6, "32223344"),
}


def tint(color, factor):
    return sum(min(255, round(((color >> i) & 255) * factor)) << i for i in (0, 8, 16))


def draw(scene, pose, look=None):
    profile = pose["profile"]
    look = look or ("guard" if profile == "tall" else "scout")
    need(look in LOOKS, "unknown block wardrobe")
    skin, hair, iris, coat, accent, pant, shoe, sleeve, fringe = LOOKS[look]
    p = dimensions(profile, "block")
    u = p["unit"]
    j, f, expr = pose["joints"], pose["frames"], pose["face"]
    skinshade = tint(skin, 0.76)
    # Paint sits on a thin layer so that a head turn still reads as a cube.
    head = scene.local(j["neck"], f["head"], u)
    head(0, 4, 0, 8, 8, 8, skin)
    head(0, 7.49, 0, 8.024, 1.04, 8.024, hair)
    back = 7.97 if look in ("plum", "fern", "amber", "grove", "scout", "frost") else 5.98
    head(0, 8 - back / 2, -4.002, 8.02, back, 0.034, hair)
    for i, height in enumerate(fringe):
        h = int(height)
        head(
            i - 3.5,
            8 - h / 2,
            4.006,
            1.001,
            h,
            0.028,
            hair if i not in (1, 6) else tint(hair, 1.09),
        )
    for side, k in SIDES.items():
        head(k * 4.004, 8 - back / 2, -1, 0.034, back, 6.01, hair)
        head(k * 4.004, 6, 2.99, 0.036, 4, 2.02, hair)
        head(k * 4.006, 3.5, 0.51, 0.038, 1, 1, skinshade)
        if (back > 7 and k > 0) or look == "grove":
            head(k * 3.51, 3.5, 4.026, 1, 5, 0.035, hair)
        if look in ("lagoon", "guard"):
            head(k * 3.5, 1, 4.005, 1, 2, 0.035, tint(hair, 1.38))
        eye = scene.local(j["eye." + side], f["head"], u)
        h = 1 - expr["blink"]
        eye(0, 0, 0.026, 2, max(0.12, h), 0.036, 0xFFF5DE if h > 0.15 else iris)
        if h > 0.15:
            eye(-0.26 * k + 0.24 * expr["gaze"], 0, 0.051, 1, h, 0.026, iris)
        b = expr["brow"]
        if abs(b) > 0.05:
            for col in (-1, 1):
                eye(
                    col * 0.5,
                    1.01 + b * (0.42 - 0.23 * k * col),
                    0.057,
                    1,
                    0.18 + 0.14 * abs(b),
                    0.032,
                    tint(hair, 0.76),
                )
    if look in ("guard", "lagoon"):
        head(0, 0.5, 4.006, 8, 1, 0.04, tint(hair, 1.24))
        head(0, 1.5, 4.006, 4, 1, 0.04, tint(hair, 1.35))
    mouth = scene.local(j["mouth"], f["head"], u)
    jaw = expr["open"]
    width = 2 - 0.84 * expr["round"] + 0.34 * expr.get("cheek", 0)
    height = (0.23 if "teeth" in expr or pose["weapon"] else 0.68) + jaw * 1.02
    mouth(
        0,
        0,
        0.06,
        width,
        height,
        0.03,
        (0x451D25 if jaw > 0.05 else 0xB0634D) if look in ("guard", "lagoon") else tint(skin, 0.35),
    )
    if jaw > 0.08 and expr.get("teeth", 0) > 0.04:
        mouth(0, 0.33 * height, 0.082, width * 0.89, 0.29 * expr["teeth"], 0.023, 0xFFEFD8)
    if jaw > 0.35:
        mouth(0, -0.31 * height, 0.084, width * 0.67, 0.23 * jaw, 0.022, 0xE27265)
    # Pivot the tunic below the cube. A short hip insert closes the waist on leans.
    body = scene.local(j["neck"], f["chest"], u)
    body(0, -6, 0, 8, 12, 4, coat)
    if N(j["neck"] - 12 * u * f["chest"][:, 1] - j["pelvis"]) > u * 0.2:
        scene.local(j["pelvis"], f["hips"], u)(0, 0.35, 0, 7.9, 1.65, 3.96, pant)

    def tile(x, down, w, h, c, z=0):
        body(x, -down, 2.012 + z * 0.022, w, h, 0.025, c)

    tile(0, 0.5, 4, 1, skinshade)
    tile(0, 1.5, 2, 1, skinshade)
    if look == "denim":
        body(0, -8.5, 0, 8.014, 7, 4.04, pant)
        for k in (-1, 1):
            tile(2.5 * k, 3, 1, 6, pant, 1)
            tile(2.5 * k, 5.5, 1, 1, 0xFFD27D, 2)
        tile(0, 8, 4, 2, tint(pant, 1.13), 2)
    elif look in ("plum", "grove", "guard"):
        tile(0, 6, 4, 12, 0x191827 if look != "guard" else 0x133843, 1)
        for k in (-1, 1):
            tile(k * 2.4, 6, 0.8, 12, accent, 2)
            tile(k * 3.42, 8, 1, 1, tint(coat, 0.71))
        if look == "guard":
            for i in range(3):
                tile(0, 3.6 + i * 2, 1, 1, accent, 3)
            tile(0, 1, 8, 2, 0xF1D29B, 3)
            tile(-2.5, 3, 1, 4, 0xF1D29B, 4)
    elif look == "honey":
        for x in range(8):
            for y in range(4):
                if (x + y) % 2:
                    tile(x - 3.5, 4.5 + y, 1, 1, accent)
        tile(0, 9, 8, 2, accent)
    elif look in ("frost", "poppy", "scout"):
        for i in range(3):
            tile(0, 0.5 + i, 6 - i * 2, 1, accent, 1)
        if look == "frost":
            tile(0, 3.5, 1, 3, accent, 1)
        if look == "scout":
            tile(0, 7, 2, 8, 0xFFE6C6, 1)
            tile(0, 1, 8, 2, accent, 2)
            tile(2.5, 2, 1, 4, accent, 3)
    elif look in ("amber", "fern"):
        for a in range(8):
            tile(
                (2.85 - 0.18 * (a % 2)) * (1 if look == "fern" else -1),
                0.5 + a,
                1.5,
                1,
                hair if a % 2 else tint(hair, 0.83),
                1,
            )
    if look == "lagoon":
        for i in range(3):
            tile(-i, 11.5 - i, 8 - 2 * i, 1, pant, 2)
    if look == "amber":
        for i in range(3):
            tile(0.75, 11.5 - i, 5 - 2 * i, 1, pant, 4)
    if look == "grove":
        for i in (0, 1):
            tile(-2.8 + i * 5.6, 2, 1.1, 4, hair, 3)
            tile(-2.64 + i * 5.28, 4.5, 0.97, 1, 0x5A3326, 3)
    if look not in ("denim", "lagoon"):
        body(0, -11.5, 0, 8.018, 1, 4.04, pant)
        body(
            0, -10.5, 0, 8.018, 1, 4.04, 0x4B2E28 if look in ("scout", "guard", "poppy") else accent
        )
        tile(0, 10.5, 1.6, 1, 0xFFCD56 if look != "poppy" else 0x708CA7, 3)
    for side, k in SIDES.items():

        def joint(name, side=side):
            return j[name + "." + side]

        def segment(a, b, base, width, colors):
            top, end = joint(a), joint(b)
            frame = axis_y(top - end, f[base][:, 2])
            add = scene.local(top, frame, u)
            for start, stop, c in colors:
                if stop > start:
                    add(0, -(stop + start) / 2, 0, width, stop - start, 4, c)

        def hinge(a, middle, b, base, width, color):
            # A recessed insert follows the angle bisector. As the two slabs
            # straighten its height tends to zero, hiding the seam at rest.
            point = joint(middle)
            incoming = unit(joint(a) - point)
            outgoing = unit(point - joint(b))
            opening = N(incoming - outgoing)
            if opening > 0.025:
                row = incoming + outgoing
                frame = axis_y(row if N(row) > 1e-6 else incoming, f[base][:, 2])
                add = scene.local(point, frame, u)
                add(0, 0, 0, width - 0.08, min(3.5, 2.22 * opening), 3.88, color)

        hinge("hip", "knee", "ankle", "feet", 3.98, pant)
        thigh, shin = p["thigh"] / u, p["shin"] / u
        segment("hip", "knee", "feet", 3.98, [(-0.07, thigh + 0.045, pant)])
        segment(
            "knee",
            "ankle",
            "feet",
            3.98,
            [
                (-0.04, shin - 1.7, pant),
                (
                    shin - 1.7,
                    shin + 0.16,
                    shoe if look in ("fern", "guard", "scout", "frost") else tint(pant, 1.21),
                ),
            ],
        )
        boot = scene.local(joint("ankle") - Y * p["sole"], f["feet"], u)
        boot(0, 0.34, 0, 3.99, 0.68, 4, 0x261C24)
        boot(0, 1.05, 0, 3.99, 0.74, 4, shoe)
        if look in ("frost", "plum", "fern"):
            patch = scene.local(
                joint("ankle"), axis_y(joint("knee") - joint("ankle"), f["feet"][:, 2]), u
            )
            patch(
                0,
                0.63,
                2.012,
                1.18,
                1.04,
                0.036,
                0xFFDD67 if look == "frost" else 0xFFEEC9 if look == "plum" else 0x937061,
            )
        if look == "denim" and k > 0:
            plate = scene.local(
                joint("wrist"), axis_y(joint("elbow") - joint("wrist"), f["chest"][:, 2]), u
            )
            for m in range(4):
                plate(
                    0,
                    m * 1.4 - 0.18,
                    0,
                    p["arm_width"] / u + 0.045,
                    1.4,
                    4.045,
                    (0x384657, 0x52667A)[m % 2],
                )
        w = p["arm_width"] / u
        upper, lower = p["upper_arm"] / u, p["forearm"] / u
        cuff = (
            tint(coat, 0.82) if look not in ("poppy", "plum", "grove", "guard", "scout") else accent
        )

        def sleeve_bands(offset, lo, hi, cuff=cuff):
            return [
                (max(lo, a - offset), min(hi, b - offset), c)
                for a, b, c in [
                    (-2, sleeve - 1.85, coat),
                    (sleeve - 1.85, sleeve - 1, cuff),
                    (sleeve - 1, 20, skin),
                ]
            ]

        hinge(
            "shoulder",
            "elbow",
            "wrist",
            "chest",
            w,
            skin if sleeve < 7 else cuff if sleeve == 7 else coat,
        )
        segment("shoulder", "elbow", "chest", w, sleeve_bands(0, -1, upper + 0.045))
        segment(
            "elbow",
            "wrist",
            "chest",
            w,
            sleeve_bands(upper, -0.04, lower + (0.28 if pose["weapon"] else 0.95)),
        )
        if pose["weapon"]:
            grip = scene.local(joint("palm"), axis_y(pose["weapon"]["axis"]), u)
            grip(0, 0, 0, 3.25, 2.62, 3.3, skin)
