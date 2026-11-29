# onrobot_python

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
![repo size](https://img.shields.io/github/repo-size/takuya-ki/onrobot_python)

Python controllers for OnRobot devices connected through the Compute Box.  
This repository integrates the former `onrobot-rg`, `onrobot-vg`, and `onrobot-sd` repositories.

| Device | Class | Interface |
|:--|:--|:--|
| RG2 / RG6 gripper | `RG` | Modbus TCP |
| VG10 / VGC10 vacuum gripper | `VG` | Modbus TCP |
| Screwdriver | `SD` | XML-RPC |

## Requirements

- Python 3.7+
  - pymodbus==2.5.3

## Installation

```bash
git clone git@github.com:takuya-ki/onrobot_python.git && cd onrobot_python && pip install -r requirements.txt
```

## Usage

1. Connect the cable between Compute Box and Tool Changer.
2. Connect an ethernet cable between Compute Box and your computer.
3. Execute the demo script for your device. `python src/demo.py <device> -h` shows the options.

### RG2 / RG6

```bash
python src/demo.py rg --gripper rg6 --ip 192.168.1.1 --port 502
```

<img src="img/rg6_2x.gif" height="200">

### VG10 / VGC10

```bash
python src/demo.py vg --ip 192.168.1.1 --port 502
```

<img src="img/vgc10_2x.gif" height="200">

### Screwdriver

```bash
python src/demo.py sd --id 0 --bit_ext 100 --ip 192.168.1.1
```

<img src="img/sd_2x.gif" height="200">

### In your own code

```python
from onrobot import RG  # run from src/ or add src/ to PYTHONPATH

rg = RG('rg6', '192.168.1.1', 502)
rg.move_gripper(800)  # target width in 1/10 mm
rg.close_connection()
```

## Author / Contributor

[Takuya Kiyokawa](https://takuya-ki.github.io/)

## License

This software is released under the MIT License, see [LICENSE](./LICENSE).
