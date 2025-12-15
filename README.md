# board-tools

## Installation

UV:

```bash
uv pip install .
```

## Usage

```python
from board_tools.ipc2581 import IPC2581

doc = IPC2581.from_file("board.xml")
print(doc.thickness_in)
for layer in doc.stackup_layers:
    print(layer.sequence, layer.thickness_mil, layer.material)
```
