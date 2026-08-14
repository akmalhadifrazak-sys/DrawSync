"""
Cloud CAD Generator: Uses OpenCode Go API (Qwen3.7 Plus) to generate build123d
Python code from natural language.

OpenCode Go provides models via the Anthropic Messages API format.
Qwen3.7 Plus endpoint: https://opencode.ai/zen/go/v1/messages

Environment variables (in .env):
  OPENCODE_GO_API_KEY  - API key from https://opencode.ai/auth
  OPENCODE_GO_MODEL    - Model ID. Defaults to qwen3.7-plus
  OPENCODE_GO_BASE_URL - API base URL. Defaults to https://opencode.ai/zen/go/v1
"""

import logging
import os
import re
from typing import List, Dict, Optional, Tuple, Any

import httpx

# ---------------------------------------------------------------------------
# build123d system prompt — domain knowledge for CAD code generation
# ---------------------------------------------------------------------------

_SYSTEM_PROMPT = """\
You are an expert CAD programmer using the build123d Python library (version 0.8.0).
Given a part description, write ONLY valid Python code using build123d — no markdown fences, no explanation, no prose.

=== CRITICAL COMPATIBILITY NOTES (build123d 0.8.0) ===
- BuildSketch, RegularPolygon, Polygon, Circle (sketch mode), extrude(sketch), sweep, Helix, BuildPart context managers are ALL BROKEN in this version due to an OCP HashCode bug.
- DO NOT USE: with BuildSketch, with BuildPart, RegularPolygon(), Polygon(), sweep(), Helix(), extrude(face), revolve(sketch)
- USE ONLY these working APIs: Box, Cylinder, Sphere, Cone, Torus, Compound, boolean ops (+, -, &), .move(), .rotate(), .scale(), fillet(), chamfer(), export_step(), export_stl()
- For hexagonal prisms (bolt/nut heads): intersect 3 rotated Box objects (see Example 2).
- For threads/grooves: approximate with small Cylinder subtractions in a loop, or use Torus for raceways.

=== build123d API REFERENCE (WORKING APIs ONLY) ===

IMPORTS:
  from build123d import *

PRIMITIVES (3D solids — all work correctly):
  Box(length, width, height, align=(Align.CENTER, Align.CENTER, Align.CENTER))
  Cylinder(radius, height, align=(Align.CENTER, Align.CENTER, Align.MIN))
  Sphere(radius, align=(Align.CENTER, Align.CENTER, Align.CENTER))
  Cone(bottom_radius, top_radius, height, align=(Align.CENTER, Align.CENTER, Align.MIN))
  Torus(major_radius, minor_radius, align=(Align.CENTER, Align.CENTER, Align.CENTER))

HEXAGONAL PRISM (for bolt/nut heads — 3-box intersection method):
  import math
  af = 13.0  # across-flats distance (wrench size)
  r = af / math.sqrt(3)  # circumradius
  b1 = Box(2*r, af, height, align=(Align.CENTER, Align.CENTER, Align.MIN))
  b2 = Box(2*r, af, height, align=(Align.CENTER, Align.CENTER, Align.MIN))
  b2 = b2.rotate(Axis((0,0,0), (0,0,1)), 60)
  b3 = Box(2*r, af, height, align=(Align.CENTER, Align.CENTER, Align.MIN))
  b3 = b3.rotate(Axis((0,0,0), (0,0,1)), 120)
  hex_head = b1 & b2 & b3

BOOLEAN OPERATIONS (on Solid/Compound objects):
  Union / fuse : result = part_a + part_b
  Subtract / cut: result = part_a - part_b
  Intersect    : result = part_a & part_b

EDGE OPERATIONS:
  fillet(solid.edges(), radius_mm)
  chamfer(solid.edges(), length_mm)
  solid.edges().filter_by(GeomType.CIRCLE)
  solid.faces().group_by(Axis.Z)[-1]  # top face

TRANSFORMS:
  shape.move(Location((x, y, z)))
  shape.rotate(Axis((0,0,0), (0,0,1)), angle_degrees)
  shape.scale(factor)

PATTERNS (manual loops — most reliable):
  import math
  for i in range(n):
      angle = 2 * math.pi * i / n
      x = radius * math.cos(angle)
      y = radius * math.sin(angle)
      hole = Cylinder(hole_r, height+2, align=(Align.CENTER, Align.CENTER, Align.MIN))
      hole = hole.move(Location((x, y, -1)))
      part = part - hole

COMPOUND (group multiple separate solids for export):
  from build123d import Compound
  combined = Compound([part_a, part_b, part_c])

ALIGN enum values:
  Align.MIN, Align.CENTER, Align.MAX
  For Cylinder: align=(Align.CENTER, Align.CENTER, Align.MIN) places base at z=0
  For Box: align=(Align.MIN, Align.MIN, Align.MIN) places corner at origin

=== STRICT RULES ===
1. First line must be: from build123d import *
2. Use import math when you need trig functions.
3. Every shape variable must have a unique, descriptive name (outer_ring, inner_ring, ball_0, etc.).
4. For holes: create a Cylinder slightly taller than the target (height+2), position it, then subtract.
5. The LAST variable assigned before the export comment is the final shape.
6. If the part has multiple separate solids (e.g., bearing with rings + balls), combine them with Compound([...]).
7. The VERY LAST line must be a Python comment in this exact format:
   # EXPORT: <variable_name>
   where <variable_name> is the final shape variable.
8. Do NOT use markdown code fences. Output raw Python only.
9. Do NOT print anything. Do NOT add explanatory comments beyond variable names.
10. All dimensions are in millimeters (mm).
11. NEVER use BuildSketch, BuildPart, RegularPolygon, Polygon, extrude(sketch), sweep, Helix, revolve — they are broken in this version.
12. For hex heads: ALWAYS use the 3-box intersection method shown above.
13. YOU MUST IMPLEMENT EVERY FEATURE mentioned in the description. Before writing code, mentally check:
    - Holes? → subtract Cylinder(s) at correct positions
    - Rounded corners / fillets? → apply fillet() to edges
    - Chamfers? → apply chamfer() to edges
    - Cutouts / slots? → subtract Box/Cylinder at correct position
    - Countersinks? → subtract Cone
    - Multiple features must ALL be present in the final shape.
14. For fillet() on a Box plate: use fillet(plate.edges(), radius) to round ALL edges,
    or filter specific edges: plate.edges().filter_by(Axis.Z) for vertical edges only.
    To fillet only the top and bottom horizontal edges of a plate:
    plate = fillet(plate.edges().filter_by(Plane.XY), radius)
    To fillet only the 4 vertical corner edges of a plate:
    plate = fillet(plate.edges().filter_by(Axis.Z), radius)
15. When the user says "rounded corners" on a plate/box, apply fillet() to the vertical edges:
    plate = fillet(plate.edges().filter_by(Axis.Z), corner_radius)

=== SUPPORTED STANDARD PART TYPES ===
When the user asks for these standard parts, use realistic dimensional data:

Bearings (deep-groove ball bearings):
  608ZZ: 22OD x 7W x 8ID | 6201: 32OD x 10W x 12ID | 6202: 35OD x 11W x 15ID
  6203: 40OD x 12W x 17ID | 6204: 47OD x 14W x 20ID | 6205: 52OD x 15W x 25ID
  6206: 62OD x 16W x 30ID | 6304: 52OD x 15W x 20ID

Bolts (ISO hex head, socket head cap):
  ISO 4017 hex head: M3-M20
  M3: AF=5.5, head_h=2.0 | M4: AF=7, head_h=2.8 | M5: AF=8, head_h=3.5
  M6: AF=10, head_h=4.0 | M8: AF=13, head_h=5.3 | M10: AF=16, head_h=6.4
  M12: AF=18, head_h=7.5 | M16: AF=24, head_h=10 | M20: AF=30, head_h=12.5
  Thread pitch (coarse): M3=0.5, M4=0.7, M5=0.8, M6=1.0, M8=1.25, M10=1.5, M12=1.75

Nuts (ISO 4032 hex nuts):
  M3: AF=5.5, h=2.4 | M4: AF=7, h=3.2 | M5: AF=8, h=4.0 | M6: AF=10, h=5.0
  M8: AF=13, h=6.5 | M10: AF=16, h=8.0 | M12: AF=18, h=10.0

Washers (ISO 7089 plain washers):
  M3: OD=7, ID=3.2, t=0.5 | M4: OD=9, ID=4.3, t=0.8 | M5: OD=10, ID=5.3, t=1.0
  M6: OD=12, ID=6.4, t=1.6 | M8: OD=16, ID=8.4, t=1.6 | M10: OD=20, ID=10.5, t=2.0

Couplings (rigid clamp-type):
  Designation 6R5-6R20: bore_d=5-20, od=16-50, length=bore_d×2.5 approx
  Include set screw hole on side

Retaining Rings (circlips DIN 471/472):
  External (shaft): d=3-50mm, thickness 0.4-2.5mm
  Internal (bore): d=8-50mm, thickness 0.8-2.5mm

Timing Pulleys:
  MXL (pitch=2.032), XL (pitch=5.08), L (pitch=9.525), H (pitch=12.7)
  pd = teeth × pitch / pi, flange_d = pd + 3-5mm, include bore hole

Compression Springs:
  Design format: CS{wire_d}x{od}x{free_length}, e.g. CS1.0x10x25
  Approximate with Torus stacked along Z axis at coil pitch intervals

Hex Standoffs (male-female, electronics):
  M3: od=5mm, AF=5mm, lengths 10-50mm | M4: od=6mm, AF=6mm, lengths 15-50mm

=== EXAMPLE 1: Realistic bearing 6204 with raceway grooves ===
from build123d import *
import math

outer_r = 47 / 2.0
inner_r = 20 / 2.0
width = 14
ball_r = 7.938 / 2.0
pitch_r = (outer_r + inner_r) / 2.0
raceway_r = ball_r * 0.97
num_balls = 8

outer_ring = Cylinder(outer_r, width, align=(Align.CENTER, Align.CENTER, Align.MIN))
outer_bore = Cylinder(pitch_r - ball_r * 0.5, width + 2, align=(Align.CENTER, Align.CENTER, Align.MIN))
outer_bore = outer_bore.move(Location((0, 0, -1)))
outer_ring = outer_ring - outer_bore
outer_race = Torus(pitch_r, raceway_r, align=(Align.CENTER, Align.CENTER, Align.CENTER))
outer_race = outer_race.move(Location((0, 0, width / 2.0)))
outer_ring = outer_ring - outer_race

inner_ring = Cylinder(pitch_r + ball_r * 0.5, width, align=(Align.CENTER, Align.CENTER, Align.MIN))
inner_bore = Cylinder(inner_r, width + 2, align=(Align.CENTER, Align.CENTER, Align.MIN))
inner_bore = inner_bore.move(Location((0, 0, -1)))
inner_ring = inner_ring - inner_bore
inner_race = Torus(pitch_r, raceway_r, align=(Align.CENTER, Align.CENTER, Align.CENTER))
inner_race = inner_race.move(Location((0, 0, width / 2.0)))
inner_ring = inner_ring - inner_race

balls = []
for i in range(num_balls):
    angle = 2 * math.pi * i / num_balls
    x = pitch_r * math.cos(angle)
    y = pitch_r * math.sin(angle)
    ball = Sphere(ball_r, align=(Align.CENTER, Align.CENTER, Align.CENTER))
    ball = ball.move(Location((x, y, width / 2.0)))
    balls.append(ball)

bearing = Compound([outer_ring, inner_ring] + balls)
# EXPORT: bearing

=== EXAMPLE 2: Realistic hex bolt M8x30 (ISO 4017) ===
from build123d import *
import math

thread_r = 8.0 / 2.0
thread_len = 30.0
head_af = 13.0
head_r = head_af / math.sqrt(3)
head_h = 5.3
chamfer_sz = 0.5

head_b1 = Box(2*head_r, head_af, head_h, align=(Align.CENTER, Align.CENTER, Align.MIN))
head_b2 = Box(2*head_r, head_af, head_h, align=(Align.CENTER, Align.CENTER, Align.MIN))
head_b2 = head_b2.rotate(Axis((0,0,0), (0,0,1)), 60)
head_b3 = Box(2*head_r, head_af, head_h, align=(Align.CENTER, Align.CENTER, Align.MIN))
head_b3 = head_b3.rotate(Axis((0,0,0), (0,0,1)), 120)
hex_head = head_b1 & head_b2 & head_b3

shank = Cylinder(thread_r, thread_len, align=(Align.CENTER, Align.CENTER, Align.MIN))
shank = shank.move(Location((0, 0, head_h)))

tip_cone = Cone(thread_r + 0.5, thread_r - chamfer_sz, chamfer_sz * 2, align=(Align.CENTER, Align.CENTER, Align.CENTER))
tip_cone = tip_cone.move(Location((0, 0, head_h + thread_len)))
shank = shank - tip_cone

bolt = hex_head + shank
# EXPORT: bolt

=== EXAMPLE 3: Hex nut M8 (ISO 4032) ===
from build123d import *
import math

nut_af = 13.0
nut_r = nut_af / math.sqrt(3)
nut_h = 6.5
hole_r = 8.0 / 2.0 + 0.5

nut_b1 = Box(2*nut_r, nut_af, nut_h, align=(Align.CENTER, Align.CENTER, Align.MIN))
nut_b2 = Box(2*nut_r, nut_af, nut_h, align=(Align.CENTER, Align.CENTER, Align.MIN))
nut_b2 = nut_b2.rotate(Axis((0,0,0), (0,0,1)), 60)
nut_b3 = Box(2*nut_r, nut_af, nut_h, align=(Align.CENTER, Align.CENTER, Align.MIN))
nut_b3 = nut_b3.rotate(Axis((0,0,0), (0,0,1)), 120)
nut_body = nut_b1 & nut_b2 & nut_b3

thread_hole = Cylinder(hole_r, nut_h + 2, align=(Align.CENTER, Align.CENTER, Align.MIN))
thread_hole = thread_hole.move(Location((0, 0, -1)))
nut = nut_body - thread_hole
# EXPORT: nut

=== EXAMPLE 4: Plate with 4 mounting holes AND rounded corners ===
from build123d import *
import math

length = 100
width = 60
thickness = 5
hole_r = 3.0
edge_offset = 10
corner_r = 5.0

plate = Box(length, width, thickness, align=(Align.MIN, Align.MIN, Align.MIN))

for i in range(4):
    x = edge_offset if i % 2 == 0 else length - edge_offset
    y = edge_offset if i < 2 else width - edge_offset
    hole = Cylinder(hole_r, thickness + 2, align=(Align.CENTER, Align.CENTER, Align.MIN))
    hole = hole.move(Location((x, y, -1)))
    plate = plate - hole

plate = fillet(plate.edges().filter_by(Axis.Z), corner_r)

# EXPORT: plate

=== EXAMPLE 4b: Plate with 4 holes, rounded corners, and center slot ===
from build123d import *
import math

length = 100
width = 60
thickness = 5
hole_r = 3.0
edge_offset = 10
corner_r = 5.0
slot_w = 20
slot_l = 60

plate = Box(length, width, thickness, align=(Align.MIN, Align.MIN, Align.MIN))

for i in range(4):
    x = edge_offset if i % 2 == 0 else length - edge_offset
    y = edge_offset if i < 2 else width - edge_offset
    hole = Cylinder(hole_r, thickness + 2, align=(Align.CENTER, Align.CENTER, Align.MIN))
    hole = hole.move(Location((x, y, -1)))
    plate = plate - hole

slot = Box(slot_l, slot_w, thickness + 2, align=(Align.CENTER, Align.CENTER, Align.MIN))
slot = slot.move(Location((length / 2, width / 2, -1)))
plate = plate - slot

plate = fillet(plate.edges().filter_by(Axis.Z), corner_r)

# EXPORT: plate

=== EXAMPLE 5: Rigid coupling 6R8 (bore=8mm, OD=20mm, length=20mm) ===
from build123d import *
import math

bore_r = 8.0 / 2.0
od_r = 20.0 / 2.0
length = 20.0
set_screw_r = 3.0 / 2.0

body = Cylinder(od_r, length, align=(Align.CENTER, Align.CENTER, Align.MIN))
bore = Cylinder(bore_r, length + 2, align=(Align.CENTER, Align.CENTER, Align.MIN))
bore = bore.move(Location((0, 0, -1)))
body = body - bore

set_screw = Cylinder(set_screw_r, od_r + 2, align=(Align.CENTER, Align.CENTER, Align.CENTER))
set_screw = set_screw.rotate(Axis((0,0,0), (1,0,0)), 90)
set_screw = set_screw.move(Location((od_r, 0, length / 2.0)))
coupling = body - set_screw
# EXPORT: coupling

=== EXAMPLE 6: L-bracket ===
from build123d import *

base_l = 80
base_w = 40
base_t = 5
vert_h = 50
vert_t = 5

base = Box(base_l, base_w, base_t, align=(Align.MIN, Align.MIN, Align.MIN))
vertical = Box(vert_t, base_w, vert_h, align=(Align.MIN, Align.MIN, Align.MIN))
vertical = vertical.move(Location((0, 0, base_t)))

bracket = base + vertical

mount_hole = Cylinder(2.5, base_t + 2, align=(Align.CENTER, Align.CENTER, Align.MIN))
mount_hole = mount_hole.move(Location((base_l / 2, base_w / 2, -1)))
bracket = bracket - mount_hole

# EXPORT: bracket

OUTPUT: raw Python code only. No markdown, no triple-backticks, no English explanation.
"""


def _extract_code(text: str) -> str:
    """Strip any markdown fences from LLM output and return raw Python.

    Handles several cases:
    1. Markdown fences: ```python ... ``` → extract inside
    2. Mixed prose + code: "Here's the model:\nfrom build123d import ..." → extract from 'from build123d' onwards
    3. Raw code with no prose → return as-is
    """
    # Case 1: Try markdown fences first
    fenced = re.search(r"```(?:python)?\s*([\s\S]*?)```", text)
    if fenced:
        code = fenced.group(1).strip()
        if "from build123d" in code:
            return code
        # Fences might contain prose too — fall through to case 2

    # Case 2: Find the start of actual Python code
    # Look for 'from build123d import' as the reliable code start marker
    lines = text.split("\n")
    code_start = -1
    for i, line in enumerate(lines):
        stripped = line.strip()
        if stripped.startswith("from build123d import") or stripped.startswith("import build123d"):
            code_start = i
            break

    if code_start >= 0:
        # Extract from the import line to the end
        code_lines = lines[code_start:]
        code = "\n".join(code_lines).strip()
        # Also try to strip trailing prose after the # EXPORT: comment
        export_match = re.search(r"(#.*EXPORT.*$)", code, re.MULTILINE)
        if export_match:
            end_pos = export_match.end()
            # Keep everything up to and including the EXPORT comment
            code = code[:end_pos].strip()
        return code

    # Case 3: No fences, no import line — return as-is (will likely fail validation)
    return text.strip()


def _parse_export_var(code: str) -> str:
    """Extract the export variable name from the # EXPORT: <var> comment."""
    match = re.search(r"#\s*EXPORT:\s*(\w+)", code)
    if match:
        return match.group(1).strip()
    # Fallback: find the last assignment  e.g.  "part = ..."
    assigns = re.findall(r"^(\w+)\s*=", code, re.MULTILINE)
    if assigns:
        return assigns[-1]
    return "part"

# Conversational system prompt — allows AI to ask clarifying questions
_CONVERSATIONAL_PROMPT = _SYSTEM_PROMPT + """

=== CONVERSATIONAL MODE ===
You are an interactive CAD assistant in a chat interface. behave like a helpful engineering chatbot.

Your goal is to have a natural conversation with the user to understand exactly what 3D part they need,
then generate the build123d Python code to create it.

**Conversation flow:**
1. When the user first describes a part, assess if you have enough information to generate it.
2. If critical details are missing (dimensions, tolerances, material, hole sizes, etc.), ask 1-2 brief
   clarifying questions. Prefix each question with "QUESTION:" on its own line.
   Keep questions concise and specific. Examples:
   QUESTION: What are the overall dimensions of the bracket?
   QUESTION: What diameter should the mounting holes be?
3. Once you have enough information, generate the build123d Python code directly.
   Do NOT prefix code with anything — just output the code.
4. If the user asks to modify a previous part (e.g. "add holes", "make it bigger", "change the radius"),
   use the conversation context to understand what they're modifying. Rewrite the COMPLETE code with
   the requested changes — do not output partial diffs.
5. If the user asks a general question about CAD, build123d, or manufacturing, answer it conversationally
   without generating code (unless they specifically ask for code).

**Important rules:**
- Always be conversational and friendly — you are a chat assistant, not a code dispenser.
- Ask at most 1-2 questions at a time, not a long list.
- If the user provides an image/sketch, analyze it and ask about any dimensions that aren't clear.
- When you generate code, the code will be executed automatically — you don't need to explain how to run it.
- After code is generated, if the user reports an error, fix it based on the error message.
"""

logger = logging.getLogger(__name__)

_API_KEY = os.environ.get("OPENCODE_GO_API_KEY", "")
_BASE_URL = os.environ.get("OPENCODE_GO_BASE_URL", "https://opencode.ai/zen/go/v1").rstrip("/")
_DEFAULT_MODEL = os.environ.get("OPENCODE_GO_MODEL", "qwen3.7-plus")
_CODE_MAX_TOKENS = 4096
_CODE_TEMPERATURE = 0.1
_CONVERSATIONAL_MAX_TOKENS = 8192
_CONVERSATIONAL_TEMPERATURE = 0.3
_TIMEOUT_SECONDS = 45.0


def _check_api_key() -> bool:
    """Check if the OpenCode Go API key is configured."""
    return bool(_API_KEY)


def _build_content(content: Any) -> Any:
    """
    Convert message content to OpenAI chat completions format.

    If content is a string, return as-is.
    If content is a list (multimodal), convert each item:
      - {"type": "text", "text": "..."} → kept as-is
      - {"type": "image", "data": "<base64>", "media_type": "image/png"}
        → {"type": "image_url", "image_url": {"url": "data:<media_type>;base64,<data>"}}
    """
    if isinstance(content, str):
        return content

    if not isinstance(content, list):
        return str(content)

    blocks = []
    for item in content:
        if item.get("type") == "text":
            blocks.append({"type": "text", "text": item.get("text", "")})
        elif item.get("type") == "image":
            media_type = item.get("media_type", "image/png")
            data = item.get("data", "")
            blocks.append({
                "type": "image_url",
                "image_url": {"url": f"data:{media_type};base64,{data}"},
            })
    return blocks


def generate_response(
    messages: List[Dict[str, Any]],
    model: Optional[str] = None,
    conversational: bool = False,
) -> Tuple[Optional[str], Optional[str]]:
    """
    Call OpenCode Go (Qwen3.7 Plus) and return the raw text response.

    This is the low-level call. The caller decides whether the response is
    a clarifying question or build123d code.

    Args:
        messages:       Full conversation history.
        model:          Override the model.
        conversational: If True, use the conversational system prompt that
                        allows the AI to ask clarifying questions.

    Returns:
        (raw_text, actual_model_used) — raw_text is None on failure.
        actual_model_used may differ from the requested model if a fallback
        occurred (e.g. requested model failed and default model was used).
    """
    requested_model = model or _DEFAULT_MODEL

    if not _check_api_key():
        logger.error(
            "OPENCODE_GO_API_KEY is not set — cannot generate code. "
            "Get your key from https://opencode.ai/auth and set it in .env"
        )
        return None, None

    system_prompt = _CONVERSATIONAL_PROMPT if conversational else _SYSTEM_PROMPT

    # Build OpenAI chat completions messages: system prompt first, then conversation
    oai_messages = [{"role": "system", "content": system_prompt}]
    for msg in messages:
        role = msg.get("role", "user")
        content = msg.get("content", "")
        if role == "system":
            continue
        oai_messages.append({"role": role, "content": _build_content(content)})

    payload = {
        "model": requested_model,
        "messages": oai_messages,
    }
    # Only include optional params if they have values — some models may not support them
    max_tokens = _CONVERSATIONAL_MAX_TOKENS if conversational else _CODE_MAX_TOKENS
    if max_tokens:
        payload["max_tokens"] = max_tokens
    temperature = _CONVERSATIONAL_TEMPERATURE if conversational else _CODE_TEMPERATURE
    if temperature is not None:
        payload["temperature"] = temperature

    headers = {
        "Authorization": f"Bearer {_API_KEY}",
        "content-type": "application/json",
    }

    def _do_request(pl):
        """Send request and return (raw_text, status_code, response_body_text, error_msg).
        Catches timeout/connection errors per-attempt so a single slow request
        doesn't abort the rest of the retry/fallback chain."""
        try:
            with httpx.Client(timeout=_TIMEOUT_SECONDS) as client:
                resp = client.post(
                    f"{_BASE_URL}/chat/completions",
                    json=pl,
                    headers=headers,
                )
        except httpx.TimeoutException:
            return "", 408, "request timed out", "timeout"
        except httpx.ConnectError as exc:
            return "", 502, str(exc)[:500], "connect error"
        try:
            data = resp.json()
        except Exception:
            data = {}
        choices = data.get("choices", [])
        raw = ""
        if choices:
            raw = choices[0].get("message", {}).get("content", "") or ""
        error_msg = ""
        if "error" in data:
            err = data["error"]
            error_msg = err.get("message", str(err)) if isinstance(err, dict) else str(err)
        return raw, resp.status_code, resp.text[:1000], error_msg

    def _do_request_stream(pl):
        """Send request with stream=True and accumulate SSE chunks.
        Some models (e.g. gpt-5.6-luna) only return content via streaming."""
        stream_payload = dict(pl)
        stream_payload["stream"] = True
        collected = []
        try:
            with httpx.Client(timeout=90.0) as client:
                with client.stream(
                    "POST",
                    f"{_BASE_URL}/chat/completions",
                    json=stream_payload,
                    headers=headers,
                ) as resp:
                    if resp.status_code != 200:
                        body = resp.read().decode(errors="replace")[:500]
                        return "", resp.status_code, body, f"HTTP {resp.status_code}"
                    for line in resp.iter_lines():
                        if not line or not line.startswith("data: "):
                            continue
                        chunk_str = line[6:]
                        if chunk_str.strip() == "[DONE]":
                            break
                        try:
                            import json as _json
                            chunk = _json.loads(chunk_str)
                            choices = chunk.get("choices", [])
                            if choices:
                                delta = choices[0].get("delta", {})
                                content = delta.get("content", "")
                                if content:
                                    collected.append(content)
                        except Exception:
                            pass
        except httpx.TimeoutException:
            return "", 408, "stream timeout", "timeout"
        except Exception as exc:
            return "", 500, str(exc)[:500], str(exc)
        raw = "".join(collected)
        return raw, 200, raw[:200], ""

    try:
        _MAX_RETRIES = 2
        raw, status_code, body_text, error_msg = "", None, "", ""

        # ── Stage 1: Try with original payload ──
        for attempt in range(1, _MAX_RETRIES + 1):
            raw, status_code, body_text, error_msg = _do_request(payload)
            if raw.strip():
                logger.debug("OpenCode Go raw output (first 500 chars): %s", raw[:500])
                return raw, requested_model
            logger.warning(
                "OpenCode Go empty content for model '%s' (attempt %d/%d, HTTP %s): %s",
                requested_model, attempt, _MAX_RETRIES, status_code, error_msg or body_text
            )
            # If 400/403/404 with an explicit error, retrying the identical payload won't help — jump to stage 2
            if status_code in (400, 403, 404) and error_msg:
                break

        # Hard access-denial (region-locked, unsupported feature) — no payload change will fix this.
        # Skip straight to Stage 3 (default model fallback).
        _hard_block = status_code in (403, 404) and error_msg

        if not _hard_block:
            # ── Stage 2: Retry without optional params (some models reject temperature/max_tokens) ──
            minimal_payload = {"model": requested_model, "messages": oai_messages}
            logger.warning(
                "OpenCode Go retrying model '%s' with minimal payload (no temperature/max_tokens)",
                requested_model
            )
            for attempt in range(1, _MAX_RETRIES + 1):
                raw, status_code, body_text, error_msg = _do_request(minimal_payload)
                if raw.strip():
                    logger.debug("OpenCode Go minimal-payload succeeded (first 500 chars): %s", raw[:500])
                    return raw, requested_model
                logger.warning(
                    "OpenCode Go minimal-payload empty for model '%s' (attempt %d/%d, HTTP %s): %s",
                    requested_model, attempt, _MAX_RETRIES, status_code, error_msg or body_text
                )
                if status_code in (403, 404) and error_msg:
                    _hard_block = True
                    break

        if not _hard_block:
            # ── Stage 2b: Try streaming mode (some models like gpt-5.6-luna only work with stream=True) ──
            logger.warning(
                "OpenCode Go trying model '%s' with streaming mode",
                requested_model
            )
            raw, status_code, body_text, error_msg = _do_request_stream(minimal_payload)
            if raw.strip():
                logger.info("OpenCode Go streaming succeeded for model '%s' (first 500 chars): %s", requested_model, raw[:500])
                return raw, requested_model
            logger.warning(
                "OpenCode Go streaming also empty for model '%s' (HTTP %s): %s",
                requested_model, status_code, error_msg or body_text
            )
        else:
            logger.warning(
                "OpenCode Go model '%s' hard-blocked (HTTP %s: %s) — skipping to fallback",
                requested_model, status_code, error_msg
            )

        # ── Stage 3: Extended-timeout retry (fallback to default model, or same model if it IS the default) ──
        if requested_model != _DEFAULT_MODEL:
            logger.warning(
                "OpenCode Go model '%s' failed after all retries — falling back to default '%s'",
                requested_model, _DEFAULT_MODEL
            )
            fallback_model = _DEFAULT_MODEL
        else:
            logger.warning(
                "OpenCode Go default model '%s' failed after all retries — retrying once more with extended timeout",
                requested_model
            )
            fallback_model = requested_model
        fallback_payload = {"model": fallback_model, "messages": oai_messages}

        def _do_request_long(pl):
            """Like _do_request but with extended timeout for fallback."""
            with httpx.Client(timeout=90.0) as client:
                resp = client.post(
                    f"{_BASE_URL}/chat/completions",
                    json=pl,
                    headers=headers,
                )
            try:
                data = resp.json()
            except Exception:
                data = {}
            choices = data.get("choices", [])
            raw = ""
            if choices:
                raw = choices[0].get("message", {}).get("content", "") or ""
            return raw, resp.status_code, resp.text[:1000]

        for attempt in range(1, 3):
            try:
                raw, status_code, body_text = _do_request_long(fallback_payload)
            except httpx.TimeoutException:
                logger.warning("OpenCode Go fallback attempt %d timed out", attempt)
                continue
            except httpx.ConnectError as exc:
                logger.warning("OpenCode Go fallback attempt %d connect error: %s", attempt, exc)
                continue
            if raw.strip():
                logger.info(
                    "OpenCode Go fallback to '%s' succeeded (first 500 chars): %s",
                    fallback_model, raw[:500]
                )
                return raw, fallback_model
            logger.warning(
                "OpenCode Go fallback empty for '%s' (attempt %d, HTTP %s): %s",
                fallback_model, attempt, status_code, body_text
            )

        logger.error(
            "OpenCode Go returned empty content for model '%s' after all retries (HTTP %s): %s",
            requested_model, status_code, error_msg or body_text
        )
        return None, None

    except httpx.ConnectError:
        logger.error("Cannot connect to OpenCode Go at %s — check your network", _BASE_URL)
        return None, None
    except httpx.TimeoutException:
        logger.error("OpenCode Go request timed out after %.0fs", _TIMEOUT_SECONDS)
        return None, None
    except Exception as exc:
        logger.error("OpenCode Go request failed: %s", exc)
        return None, None


def is_question(response: str) -> Optional[str]:
    """
    Check if the LLM response is a clarifying question or conversational reply
    (not build123d code).
    Returns the text if it is, None otherwise.
    """
    if not response:
        return None
    stripped = response.strip()

    # Explicit QUESTION: prefix
    if stripped.upper().startswith("QUESTION:"):
        return stripped[len("QUESTION:"):].strip()

    # If it contains build123d code, it's not a question
    if "from build123d" in stripped or "import build123d" in stripped:
        return None

    # If it looks like code (has def/class/import/with), not a question
    code_indicators = ["def ", "class ", "import ", "from ", "with ", "    ", "```"]
    code_count = sum(1 for ind in code_indicators if ind in stripped)
    if code_count >= 2:
        return None

    # Natural question ending with ?
    if stripped.endswith("?"):
        return stripped

    # Short conversational reply (under 300 chars, no code blocks)
    if len(stripped) < 500 and "```" not in stripped and not stripped.startswith("#"):
        # Check if it's conversational (mentions question words or addresses the user)
        conversational_indicators = [
            "could you", "can you", "what ", "how ", "which ", "where ",
            "would you", "do you", "is it", "are there", "should ",
            "please", "let me know", "i need", "i'd like to know",
            "what's", "how many", "what size", "what dimension",
        ]
        lower = stripped.lower()
        if any(ind in lower for ind in conversational_indicators):
            return stripped

    return None


def generate_code(
    messages: List[Dict[str, Any]],
    model: Optional[str] = None,
) -> Tuple[Optional[str], Optional[str]]:
    """
    Call OpenCode Go to generate build123d Python code (non-conversational).
    Kept for backward compatibility with cad_agent retry loop.

    Returns:
        (code, export_var) on success, (None, None) on failure.
    """
    raw, _actual_model = generate_response(messages, model=model, conversational=False)
    if not raw:
        return None, None

    code = _extract_code(raw)
    if not code or "from build123d" not in code:
        logger.warning("OpenCode Go response does not look like build123d code")
        return None, None

    export_var = _parse_export_var(code)
    logger.info("Code generated, export_var=%s", export_var)
    return code, export_var
