# ipc2581.py
# Minimal IPC-2581 XML parser.

# Usage:
#     from board_tools.ipc2581 import IPC2581
#     doc = IPC2581.from_file("2025-12-15/ipc2581.xml")
#     print(doc.thickness_in)              # overall board thickness (inches)
#     print(doc.outline.width_in)          # board width (inches)
#     for layer in doc.stackup_layers:
#         print(layer.sequence, layer.ref, layer.thickness_mil, layer.material)

import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional

_NS = {"ipc": "http://webstds.ipc.org/2581"}


def _norm(text: str) -> str:
    """Normalize IDs for loose matching (strip non-alnum, uppercase)."""
    return re.sub(r"[^A-Za-z0-9]+", "", text or "").upper()


@dataclass
class BoardOutline:
    width_in: Optional[float]
    height_in: Optional[float]
    min_x: Optional[float]
    max_x: Optional[float]
    min_y: Optional[float]
    max_y: Optional[float]

    @property
    def width_mil(self) -> Optional[float]:
        return None if self.width_in is None else self.width_in * 1000.0

    @property
    def height_mil(self) -> Optional[float]:
        return None if self.height_in is None else self.height_in * 1000.0


@dataclass
class StackupLayer:
    sequence: int
    ref: str
    thickness_in: float
    function: str
    side: str
    material: Optional[str]

    @property
    def thickness_mil(self) -> float:
        return self.thickness_in * 1000.0


class IPC2581:
    def __init__(
        self,
        stackup_layers: List[StackupLayer],
        thickness_in: Optional[float],
        outline: BoardOutline,
    ):
        self.stackup_layers = stackup_layers
        self.thickness_in = thickness_in
        self.outline = outline

    @classmethod
    def from_file(cls, path: str | Path) -> "IPC2581":
        """
        Parse an IPC-2581 XML file into a lightweight object model.
        """
        path = Path(path)
        root = ET.parse(path).getroot()

        spec_texts: Dict[str, List[str]] = {}
        for spec in root.findall(".//ipc:Spec", _NS):
            sid = spec.attrib.get("name", "")
            texts = [
                prop.attrib.get("text")
                for prop in spec.findall(".//ipc:Property", _NS)
                if prop.attrib.get("text")
            ]
            if not texts:
                continue
            spec_texts[_norm(sid)] = texts
            spec_texts[_norm(f"SPEC_{sid}")] = texts
            base = re.sub(r"[_\\s]+\\d+$", "", sid)
            spec_texts[_norm(base)] = texts
            spec_texts[_norm(f"SPEC_{base}")] = texts

        layer_defs: Dict[str, Dict[str, str]] = {}
        for lyr in root.findall(".//ipc:Layer", _NS):
            layer_defs[lyr.attrib.get("name", "")] = {
                "function": lyr.attrib.get("layerFunction", ""),
                "side": lyr.attrib.get("side", ""),
            }

        stack_layers: List[StackupLayer] = []
        for sl in root.findall(".//ipc:StackupLayer", _NS):
            try:
                seq = int(sl.attrib.get("sequence", "0"))
            except ValueError:
                seq = 0
            ref = sl.attrib.get("layerOrGroupRef", "")
            try:
                thickness_in = float(sl.attrib.get("thickness", "0") or 0.0)
            except ValueError:
                thickness_in = 0.0

            info = layer_defs.get(ref, {})
            spec_ref = sl.find("ipc:SpecRef", _NS)
            material = None
            if spec_ref is not None:
                sid = spec_ref.attrib.get("id", "")
                texts = spec_texts.get(_norm(sid), [])
                for t in texts:
                    if t and t.strip():
                        material = t.strip()
                        break

            # Fallback for dielectrics if no explicit material found
            if material is None and "DIEL" in info.get("function", "").upper():
                material = "FR4"

            stack_layers.append(
                StackupLayer(
                    sequence=seq,
                    ref=ref,
                    thickness_in=thickness_in,
                    function=info.get("function", ""),
                    side=info.get("side", ""),
                    material=material,
                )
            )

        stack_layers.sort(key=lambda l: l.sequence)

        group = root.find(".//ipc:StackupGroup", _NS)
        thickness_in = None
        if group is not None:
            try:
                thickness_in = float(group.attrib.get("thickness", "0") or 0.0)
            except ValueError:
                thickness_in = None

        outline = cls._parse_outline(root)
        return cls(
            stackup_layers=stack_layers, thickness_in=thickness_in, outline=outline
        )

    @staticmethod
    def _parse_outline(root: ET.Element) -> BoardOutline:
        coords = []
        for tag in ["PolyBegin", "PolyStepSegment", "ArcCenter", "ArcStart", "ArcEnd"]:
            for node in root.findall(
                f".//ipc:Step[@type='BOARD']/ipc:Profile//ipc:{tag}", _NS
            ):
                try:
                    coords.append((float(node.attrib["x"]), float(node.attrib["y"])))
                except (KeyError, ValueError):
                    continue
        if not coords:
            return BoardOutline(None, None, None, None, None, None)
        xs = [c[0] for c in coords]
        ys = [c[1] for c in coords]
        min_x, max_x, min_y, max_y = min(xs), max(xs), min(ys), max(ys)
        return BoardOutline(
            width_in=max_x - min_x,
            height_in=max_y - min_y,
            min_x=min_x,
            max_x=max_x,
            min_y=min_y,
            max_y=max_y,
        )
