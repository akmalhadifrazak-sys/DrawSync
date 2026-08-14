"""
CAD Agent: Orchestrates OpenCode Go code generation + execution + validation loop.

Flow per attempt:
  1. Call cloud_generator.generate_code() → build123d Python + export var
  2. Call freecad_runner.generate_outputs() → run script, export STEP/STL
  3a. Success → inspect geometry via trimesh, return full result dict
  3b. Failure → append stderr to conversation, retry (max_attempts)
"""

import logging
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)


def _geometry_info(stl_path: Optional[str]) -> Dict[str, Any]:
    """Load the exported STL and return volume + bounding-box info."""
    if not stl_path:
        return {}
    try:
        import trimesh
        mesh = trimesh.load(stl_path, force="mesh")
        if not hasattr(mesh, "volume"):
            return {}
        bounds = mesh.bounds  # [[xmin,ymin,zmin],[xmax,ymax,zmax]]
        bbox = [
            round(float(bounds[1][0] - bounds[0][0]), 3),
            round(float(bounds[1][1] - bounds[0][1]), 3),
            round(float(bounds[1][2] - bounds[0][2]), 3),
        ]
        return {
            "volume_mm3": round(float(mesh.volume), 3),
            "bbox_mm": bbox,
        }
    except Exception as exc:
        logger.warning("trimesh geometry inspection failed: %s", exc)
        return {}


def _sanitise_name(text: str) -> str:
    """Turn user text into a safe Python/filename identifier."""
    name = re.sub(r"[^\w]+", "_", text.lower()).strip("_")
    return name[:40] or "ai_part"


def _check_missing_features(text: str, code: str) -> List[str]:
    """Check if generated code is missing features mentioned in the prompt.
    Returns a list of missing feature descriptions (empty if all present)."""
    missing = []
    text_lower = text.lower()
    code_lower = code.lower()

    # Holes
    if any(w in text_lower for w in ["hole", "holes", "mounting hole", "bolt hole"]):
        has_hole = any(w in code_lower for w in ["cylinder", "hole"])
        if not has_hole:
            missing.append("holes (no Cylinder subtraction found in code)")

    # Rounded corners / fillets
    if any(w in text_lower for w in ["rounded corner", "rounded edge", "fillet", "round corner"]):
        has_fillet = "fillet" in code_lower
        if not has_fillet:
            missing.append("rounded corners (no fillet() call found in code)")

    # Chamfers
    if "chamfer" in text_lower:
        has_chamfer = "chamfer" in code_lower
        if not has_chamfer:
            missing.append("chamfer (no chamfer() call found in code)")

    # Slots / cutouts
    if any(w in text_lower for w in ["slot", "cutout", "pocket", "notch", "groove"]):
        has_cutout = any(w in code_lower for w in ["box(", "cylinder("]) and "-" in code_lower
        if not has_cutout:
            missing.append("slot/cutout (no subtraction found in code)")

    # Countersink
    if "countersink" in text_lower or "counter-sink" in text_lower:
        has_cs = "cone" in code_lower
        if not has_cs:
            missing.append("countersink (no Cone subtraction found in code)")

    # Thread
    if "thread" in text_lower and "bolt" not in text_lower and "nut" not in text_lower:
        has_thread = any(w in code_lower for w in ["cylinder", "helix", "thread"])
        if not has_thread:
            missing.append("thread feature")

    return missing


def run_conversational(
    messages: List[Dict[str, Any]],
    output_dir: Path,
    max_attempts: int = 5,
    image_data: Optional[str] = None,
    image_media_type: Optional[str] = None,
    model: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Conversational entry point: send full chat history to OpenCode Go.

    If the AI asks a clarifying question, return it immediately (no code execution).
    If the AI generates code, run the execute → validate → retry loop.

    Args:
        messages:          Full conversation history (user + assistant turns).
        output_dir:        Where to write generated files.
        max_attempts:      Max retry count for code execution failures.
        image_data:        Optional base64-encoded image.
        image_media_type:  MIME type for the image.

    Returns a dict with:
      - type:             "question" or "result"
      - question:         (str)  present if type == "question"
      - macro, stl_path, etc.  present if type == "result"
    """
    from .cloud_generator import generate_response, is_question, _extract_code, _parse_export_var
    from .freecad_runner import generate_outputs

    agent_log: List[str] = []

    # First call — conversational mode (AI may ask a question or generate code)
    raw, actual_model = generate_response(messages, model=model, conversational=True)
    if raw is None:
        model_name = model or "default model"
        default_name = "qwen3.7-plus"
        if model and model != default_name:
            agent_log.append(f"⚠️ AI model '{model_name}' did not respond (fallback to '{default_name}' was also tried). Try selecting a different model.")
        else:
            agent_log.append(f"⚠️ AI model '{model_name}' did not respond. Check backend logs for details.")
        return {
            "type": "error",
            "message": f"AI model '{model_name}' did not respond",
            "agent_log": agent_log,
        }

    # Surface fallback to the user if the actual model used differs from what they requested
    model_fallback = bool(model and actual_model and actual_model != model)
    if model_fallback:
        agent_log.append(f"⚠️ Model '{model}' unavailable — used '{actual_model}' instead.")

    # Check if the AI is asking a clarifying question
    question = is_question(raw)
    if question:
        agent_log.append(f"💬 AI question: {question}")
        return {
            "type": "question",
            "question": question,
            "actual_model": actual_model,
            "model_fallback": model_fallback,
            "agent_log": agent_log,
        }

    # Not a question — try to extract code
    code = _extract_code(raw)
    if not code or "from build123d" not in code:
        agent_log.append("⚠️ AI response was neither a question nor valid build123d code.")
        return {
            "type": "error",
            "message": "AI did not produce valid code or a question",
            "raw": raw[:500],
            "agent_log": agent_log,
        }

    export_var = _parse_export_var(code)
    base_name = _sanitise_name(str(messages[-1].get("content", "ai_part"))[:80])

    # Enter the execute → validate → retry loop
    exec_messages = list(messages)
    exec_messages.append({"role": "assistant", "content": raw})

    for attempt in range(1, max_attempts + 1):
        agent_log.append(f"🤖 Attempt {attempt}/{max_attempts} — executing build123d code...")
        logger.info("Conversational agent attempt %d/%d", attempt, max_attempts)

        result = generate_outputs(
            script_code=code,
            base_name=base_name,
            output_dir=Path(output_dir),
            show_shapes=[export_var] if export_var else None,
        )

        if result.get("executed"):
            geometry = _geometry_info(result.get("stl_path"))
            geo_str = ""
            if geometry:
                v = geometry.get("volume_mm3", "?")
                b = geometry.get("bbox_mm", [])
                bb = f"{b[0]}x{b[1]}x{b[2]} mm" if len(b) == 3 else "?"
                geo_str = f" | Volume: {v} mm3 | BBox: {bb}"
            agent_log.append(f"Generated on attempt {attempt}{geo_str}")
            return {
                "type": "result",
                "macro": code,
                "filename": f"{base_name}.py",
                "script_path": result.get("script_path"),
                "step_path": result.get("step_path"),
                "stl_path": result.get("stl_path"),
                "fcstd_path": None,
                "executed": True,
                "message": result.get("message", ""),
                "source": "opencode-go-agent",
                "attempts": attempt,
                "geometry": geometry,
                "actual_model": actual_model,
                "model_fallback": model_fallback,
                "agent_log": agent_log,
            }

        # Failure — feed stderr back to LLM
        stderr = result.get("message", "Unknown error")
        agent_log.append(f"Attempt {attempt} failed: {stderr[:200]}")
        logger.warning("Attempt %d failed: %s", attempt, stderr[:300])

        if attempt < max_attempts:
            exec_messages.append({
                "role": "user",
                "content": (
                    f"That code produced an error:\n\n{stderr}\n\n"
                    "Fix the code so it runs correctly with build123d. "
                    "Return ONLY the corrected Python code, nothing else."
                ),
            })
            raw, retry_actual_model = generate_response(exec_messages, model=model, conversational=False)
            if raw is None:
                agent_log.append("OpenCode Go did not respond on retry.")
                break
            if retry_actual_model:
                actual_model = retry_actual_model
            code = _extract_code(raw)
            if not code or "from build123d" not in code:
                agent_log.append("Retry response was not valid build123d code.")
                break
            export_var = _parse_export_var(code)
            exec_messages.append({"role": "assistant", "content": raw})

    return {
        "type": "error",
        "macro": code or "",
        "filename": f"{base_name}.py",
        "executed": False,
        "message": "Agent failed after max attempts.",
        "source": "opencode-go-agent",
        "attempts": max_attempts,
        "geometry": {},
        "actual_model": actual_model,
        "model_fallback": model_fallback,
        "agent_log": agent_log,
    }


def run_agent(
    text: str,
    output_dir: Path,
    max_attempts: int = 5,
    image_data: Optional[str] = None,
    image_media_type: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Run the full OpenCode Go -> execute -> validate agent loop.
    (Non-conversational, one-shot mode — kept for backward compatibility.)

    Args:
        text:             Natural language part description.
        output_dir:       Where to write generated files.
        max_attempts:     Max retry count.
        image_data:       Optional base64-encoded image (e.g. sketch, drawing).
        image_media_type: MIME type for the image (e.g. "image/png").

    Returns a dict with the same keys as /cad/generate plus:
      - attempts        (int)   number of LLM calls made
      - geometry        (dict)  volume_mm3, bbox_mm  (empty if STL missing)
      - agent_log       (list)  per-attempt status messages for the frontend
      - source          (str)   "opencode-go-agent"
    """
    from .cloud_generator import generate_code
    from .freecad_runner import generate_outputs

    base_name = _sanitise_name(text)
    output_dir = Path(output_dir)

    # Build the first user message — multimodal if an image was provided
    if image_data and image_media_type:
        first_content = [
            {"type": "image", "data": image_data, "media_type": image_media_type},
            {"type": "text", "text": text},
        ]
    else:
        first_content = text

    messages: List[Dict[str, Any]] = [
        {"role": "user", "content": first_content},
    ]

    agent_log: List[str] = []
    last_result: Dict[str, Any] = {}

    for attempt in range(1, max_attempts + 1):
        logger.info("CAD Agent attempt %d/%d for: %s", attempt, max_attempts, text[:80])
        if image_data:
            agent_log.append(f"📷 Image attached — generating build123d code from image + text...")
        agent_log.append(f"🤖 Attempt {attempt}/{max_attempts} — OpenCode Go (Qwen3.7 Plus) generating build123d code...")

        code, export_var = generate_code(messages)

        if code is None:
            msg = f"⚠️ Attempt {attempt}: OpenCode Go did not return valid code. Is OPENCODE_GO_API_KEY set in .env?"
            agent_log.append(msg)
            logger.warning(msg)
            break

        # ── Feature validation: check if code includes all mentioned features ──
        missing = _check_missing_features(text, code)
        if missing and attempt < max_attempts:
            missing_str = "; ".join(missing)
            agent_log.append(f"⚠️ Code missing features: {missing_str} — asking OpenCode Go to fix...")
            logger.warning("Missing features on attempt %d: %s", attempt, missing_str)
            messages.append({"role": "assistant", "content": code})
            messages.append({
                "role": "user",
                "content": (
                    f"Your code is missing the following features from the description:\n"
                    f"{missing_str}\n\n"
                    f"Rewrite the code to include ALL features. "
                    f"Return ONLY the corrected Python code, nothing else."
                ),
            })
            continue
        elif missing:
            agent_log.append(f"⚠️ Code may be missing: {'; '.join(missing)} (last attempt, proceeding anyway)")

        agent_log.append(f"📝 Code generated ({len(code)} chars), export_var={export_var}. Running...")

        result = generate_outputs(
            script_code=code,
            base_name=base_name,
            output_dir=output_dir,
            show_shapes=[export_var] if export_var else None,
        )
        last_result = result

        if result.get("executed"):
            geometry = _geometry_info(result.get("stl_path"))
            geo_str = ""
            if geometry:
                v = geometry.get("volume_mm3", "?")
                b = geometry.get("bbox_mm", [])
                bb = f"{b[0]}×{b[1]}×{b[2]} mm" if len(b) == 3 else "?"
                geo_str = f" | Volume: {v} mm³ | BBox: {bb}"

            agent_log.append(f"✅ Generated on attempt {attempt}{geo_str}")
            logger.info("CAD Agent succeeded on attempt %d%s", attempt, geo_str)

            return {
                "macro": code,
                "filename": f"{base_name}.py",
                "script_path": result.get("script_path"),
                "step_path": result.get("step_path"),
                "stl_path": result.get("stl_path"),
                "fcstd_path": None,
                "executed": True,
                "message": result.get("message", ""),
                "source": "opencode-go-agent",
                "attempts": attempt,
                "geometry": geometry,
                "agent_log": agent_log,
            }

        # ── Failure path: feed stderr back to LLM ───────────────────────
        stderr = result.get("message", "Unknown error")
        err_msg = f"⚠️ Attempt {attempt} failed: {stderr[:200]}"
        agent_log.append(err_msg)
        logger.warning("Attempt %d failed: %s", attempt, stderr[:300])

        messages.append({"role": "assistant", "content": code})
        messages.append({
            "role": "user",
            "content": (
                f"That code produced an error:\n\n{stderr}\n\n"
                "Fix the code so it runs correctly with build123d. "
                "Return ONLY the corrected Python code, nothing else."
            ),
        })

    # All attempts exhausted
    agent_log.append(f"❌ All {max_attempts} attempts failed. Returning last result.")
    logger.error("CAD Agent exhausted all %d attempts for: %s", max_attempts, text[:80])

    return {
        "macro": last_result.get("message", ""),
        "filename": f"{base_name}.py",
        "script_path": last_result.get("script_path"),
        "step_path": None,
        "stl_path": None,
        "fcstd_path": None,
        "executed": False,
        "message": last_result.get("message", "Agent failed after max attempts."),
        "source": "opencode-go-agent",
        "attempts": max_attempts,
        "geometry": {},
        "agent_log": agent_log,
    }
