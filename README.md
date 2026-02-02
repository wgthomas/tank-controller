# Tank Controller

Drive brushed-motor RC tanks from a laptop over ELRS. No radio transmitter, no Arduino, no flight controller — just Python, a USB TX module, and a PWM receiver.

```mermaid
graph LR
    A["🖥️ Laptop<br/><i>Python</i>"] -->|USB / CRSF<br/>420kbaud| B["📡 ELRS TX Module<br/><i>BetaFPV Micro 1W</i>"]
    B -.->|2.4GHz| C["📻 ELRS PWM Receiver<br/><i>RadioMaster ER5C V2</i>"]
    C -->|CH1 PWM| D["⚙️ Left ESC"]
    C -->|CH2 PWM| E["⚙️ Right ESC"]
    D --> F["🔄 Left Motor"]
    E --> G["🔄 Right Motor"]

    style A fill:#2d3748,stroke:#4299e1,color:#fff
    style B fill:#2d3748,stroke:#ed8936,color:#fff
    style C fill:#2d3748,stroke:#48bb78,color:#fff
    style D fill:#4a5568,stroke:#a0aec0,color:#fff
    style E fill:#4a5568,stroke:#a0aec0,color:#fff
    style F fill:#4a5568,stroke:#a0aec0,color:#fff
    style G fill:#4a5568,stroke:#a0aec0,color:#fff
```

## Parts

### TX Side (one per control station)

| Part | Price |
|------|-------|
| BetaFPV ELRS Micro TX 1W 2.4GHz | ~$40 |
| USB-C data cable | ~$3 |

### RX Side (one per vehicle)

| Part | Price |
|------|-------|
| RadioMaster ER5C V2 2.4GHz ELRS PWM Receiver | ~$18 |
| OR BetaFPV ELRS Micro PWM Receiver | ~$15 |

**~$55-60 total. Each additional vehicle is just another $15-18 receiver.**

### Scaling

```mermaid
graph TB
    subgraph "Control Station"
        L1["🖥️ Laptop"] -->|USB| TX1["📡 TX Module"]
    end

    subgraph "Vehicle Fleet"
        TX1 -.->|2.4GHz<br/>Bind Phrase A| RX1["📻 RX → Tank 1"]
        TX1 -.->|Bind Phrase B| RX2["📻 RX → Tank 2"]
        TX1 -.->|Bind Phrase C| RX3["📻 RX → Tank 3"]
    end

    style L1 fill:#2d3748,stroke:#4299e1,color:#fff
    style TX1 fill:#2d3748,stroke:#ed8936,color:#fff
    style RX1 fill:#2d3748,stroke:#48bb78,color:#fff
    style RX2 fill:#2d3748,stroke:#48bb78,color:#fff
    style RX3 fill:#2d3748,stroke:#48bb78,color:#fff
```

## Install

```
pip install -r requirements.txt
```

## Usage

### Keyboard (WASD)

```
python keyboard_test.py COM3
```

`W`/`S` = forward/reverse, `A`/`D` = turn, `Q`/`E` = pivot in place, `Space` = stop, `+`/`-` = adjust speed, `Esc` = quit.

### Gamepad

```
python gamepad_test.py COM3
python gamepad_test.py --list          # find connected joysticks
```

Left stick drives. `A` = emergency stop, `B` = cycle speed preset, `Start` = quit.

### Vision (stub)

```
python vision_stub.py COM3
```

Opens webcam, runs frames through `VisionModel.predict()` → throttle/steering. Press `S` to toggle drive, `Q` to quit. Replace the stub model in `vision_stub.py` with your own.

### Dry run (no hardware)

All scripts support `--dry-run` to test without a TX module connected:

```
python keyboard_test.py --dry-run COM3
```

## Python API

```python
from crsf_tank import TankController

with TankController("COM3") as tank:
    tank.drive(0.5, 0.0)    # 50% forward, straight
    tank.drive(0.0, 0.5)    # pivot right
    tank.drive(-0.3, -0.2)  # reverse, slight left
    tank.stop()
    tank.send()
```

`drive(throttle, steering)` does differential mixing:
- `throttle`: -1.0 (full reverse) to 1.0 (full forward)
- `steering`: -1.0 (full left) to 1.0 (full right)

For direct motor control: `drive_raw(left, right)`.

```mermaid
graph TD
    subgraph "Differential Mixing"
        IN["drive(throttle, steering)"] --> MIX["left = throttle + steering<br/>right = throttle - steering"]
        MIX --> CLAMP["Clamp & scale to [-1, 1]"]
        CLAMP --> CH1["CH1 → Left ESC"]
        CLAMP --> CH2["CH2 → Right ESC"]
    end

    subgraph "Examples"
        E1["drive(1.0, 0.0)<br/>⬆️ Forward"] ~~~ E2["drive(0.0, 1.0)<br/>↩️ Pivot right"]
        E2 ~~~ E3["drive(0.5, 0.3)<br/>↗️ Forward-right"]
    end

    style IN fill:#2d3748,stroke:#4299e1,color:#fff
    style MIX fill:#2d3748,stroke:#ed8936,color:#fff
    style CLAMP fill:#2d3748,stroke:#48bb78,color:#fff
    style CH1 fill:#4a5568,stroke:#a0aec0,color:#fff
    style CH2 fill:#4a5568,stroke:#a0aec0,color:#fff
    style E1 fill:#2f855a,stroke:#2f855a,color:#fff
    style E2 fill:#d69e2e,stroke:#d69e2e,color:#fff
    style E3 fill:#4299e1,stroke:#4299e1,color:#fff
```

## CRSF Protocol

```mermaid
packet-beta
  0-7: "SYNC (0xC8)"
  8-15: "LENGTH (24)"
  16-23: "TYPE (0x16)"
  24-198: "16 × 11-bit RC Channels (22 bytes)"
  199-206: "CRC8"
```

- 420000 baud, 8N1
- Frame type `0x16` (RC Channels Packed): 16 channels × 11 bits
- Channel values: 172 (1000μs) → 992 (1500μs) → 1811 (2000μs)
- CRC8 with polynomial 0xD5

```mermaid
graph LR
    subgraph "Channel Value Range"
        MIN["172<br/>-100%<br/>1000μs"] ---|"← reverse · · · neutral · · · forward →"| CENTER["992<br/>0%<br/>1500μs"]
        CENTER ---|""| MAX["1811<br/>+100%<br/>2000μs"]
    end

    style MIN fill:#c53030,stroke:#c53030,color:#fff
    style CENTER fill:#4a5568,stroke:#a0aec0,color:#fff
    style MAX fill:#2f855a,stroke:#2f855a,color:#fff
```

## Hardware Setup

### TX Module (one-time)

1. Plug BetaFPV Micro TX into laptop USB
2. Enter WiFi mode (hold boot button or use ELRS Configurator)
3. In WiFi WebUI, remap CRSF TX/RX to USB UART pins (pins 1 and 3)
4. Save, reboot — module appears as a COM port

### Receiver (per vehicle)

1. Power receiver (5-9V from ESC BEC or battery)
2. Enter WiFi mode (power on without TX bound, wait 60s)
3. In WiFi WebUI:
   - Set binding phrase (must match TX)
   - CH1/CH2 output: PWM 50Hz
   - Failsafe: 1500μs on all channels (neutral/stop)
4. Power cycle — receiver links to TX

## Failsafe

On signal loss, the receiver outputs configured failsafe values (1500μs = neutral). ESCs stop. The Python library also sends neutral on disconnect.
