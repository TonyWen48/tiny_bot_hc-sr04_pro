# Yahboom Tiny:bit 標準款 + micro:bit V2
# 在 Microsoft MakeCode 的 Python 頁籤貼上整份程式。
# 使用 MakeCode 內建 API 與原廠車板 I2C 指令，無須安裝擴充套件。
# A 啟動，B 停車。OLED 顯示距離，5×5 LED 顯示行進方向。
# OLED 預設 SSD1306 128×64、I2C 0x3C，接線與指令說明見檔尾。
# 車板指令參考：https://github.com/YahboomTechnology/Tiny-bitLib/blob/master/main.ts

MOTOR_SPEED = 75
STOP_CM = 20
ALERT_CM = 40
REVERSE_MS = 300
TURN_MS = 360
DIRECTION_PAUSE_MS = 70
SETTLE_MS = 120
SAMPLE_MS = 60
BEEP_MS = 55
OLED_ADDR = 0x3C
OLED_UPDATE_MS = 200
OLED_X = 19
OLED_FIRST_PAGE = 2

ARROW_STOP = 0
ARROW_UP = 1
ARROW_DOWN = 2
ARROW_RIGHT = 3

READY = 0
WAIT_TO_REVERSE = 1
REVERSING = 2
WAIT_TO_TURN = 3
TURNING = 4
RECHECK = 5

enabled = False
phase = READY
phase_until = 0
next_measure = 0
distance = 0
next_beep = 0
beep_until = 0
beep_interval = 0
last_arrow = -1
last_oled_cm = -1
next_oled_refresh = 0

# 5×7 字形，每列是 5 個直欄的點陣資料。順序為 0–9、C、M、橫線與空白。
OLED_FONT = [
    62, 65, 65, 65, 62, 0, 66, 127, 64, 0,
    98, 81, 73, 73, 70, 34, 65, 73, 73, 54,
    24, 20, 18, 127, 16, 47, 73, 73, 73, 49,
    62, 73, 73, 73, 50, 1, 113, 9, 5, 3,
    54, 73, 73, 73, 54, 38, 73, 73, 73, 62,
    62, 65, 65, 65, 34, 127, 2, 12, 2, 127,
    8, 8, 8, 8, 8, 0, 0, 0, 0, 0
]

def show_direction(direction: number):
    global last_arrow
    if direction == last_arrow:
        return
    last_arrow = direction
    # 每個數字代表一橫列。最低位對應最左側 LED。
    if direction == ARROW_UP:
        rows = [4, 14, 21, 4, 4]
    elif direction == ARROW_DOWN:
        rows = [4, 4, 21, 14, 4]
    elif direction == ARROW_RIGHT:
        rows = [4, 8, 31, 8, 4]
    else:
        rows = [17, 10, 4, 10, 17]  # 停車顯示 ×
    for y in range(5):
        for x in range(5):
            if (rows[y] & (1 << x)) != 0:
                led.plot(x, y)
            else:
                led.unplot(x, y)

def oled_commands(commands):
    command_count = 0
    for command in commands:
        command_count += 1

    packet = bytearray(command_count + 1)
    packet[0] = 0x00  # 第一個位元組標記後續資料為 OLED 命令。
    for i in range(command_count):
        packet[i + 1] = commands[i]
    pins.i2c_write_buffer(OLED_ADDR, packet, False)

def oled_position(page: number, column: number):
    # SSD1306 Page Addressing：一頁有 8 列像素。
    oled_commands([0xB0 + page, column & 15, 0x10 + (column >> 4)])

def oled_init():
    oled_commands([0xAE, 0xD5, 0x80, 0xA8, 0x3F, 0xD3, 0x00, 0x40,
                   0x8D, 0x14, 0x20, 0x02, 0xA1, 0xC8, 0xDA, 0x12,
                   0x81, 0x8F, 0xD9, 0xF1, 0xDB, 0x40, 0xA4, 0xA6,
                   0x2E])
    blank = bytearray(33)
    blank[0] = 0x40  # 控制位元組：後面是畫面資料。
    for page in range(8):
        oled_position(page, 0)
        for chunk in range(4):
            pins.i2c_write_buffer(OLED_ADDR, blank, False)
    oled_commands([0xAF])

def oled_show_distance(value: number):
    # 右對齊三位數，後面固定顯示 CM。讀值無效時顯示 --CM。
    symbols = [13, 12, 12, 10, 11]
    if value > 0:
        symbols[0] = 13
        symbols[1] = 13
        symbols[2] = value % 10
        if value >= 10:
            symbols[1] = Math.floor(value / 10) % 10
        if value >= 100:
            symbols[0] = Math.floor(value / 100) % 10

    # 字形放大 3 倍。每頁 90 欄，分成三包，每包送 30 欄。
    for page_offset in range(3):
        oled_position(OLED_FIRST_PAGE + page_offset, OLED_X)
        packet = bytearray(31)
        packet[0] = 0x40
        out = 1
        for column in range(30):
            char_index = Math.floor(column / 6)
            char_column = column % 6
            pixel_byte = 0
            if char_column < 5:
                original = OLED_FONT[symbols[char_index] * 5 + char_column]
                for bit in range(8):
                    glyph_row = Math.floor((page_offset * 8 + bit) / 3)
                    if glyph_row < 7 and (original & (1 << glyph_row)) != 0:
                        pixel_byte = pixel_byte | (1 << bit)
            for repeat in range(3):
                packet[out] = pixel_byte
                out += 1
            if out == 31:
                pins.i2c_write_buffer(OLED_ADDR, packet, False)
                out = 1

def update_oled(now: number):
    global next_oled_refresh, last_oled_cm
    if now >= next_oled_refresh and distance != last_oled_cm:
        oled_show_distance(distance)
        last_oled_cm = distance
        next_oled_refresh = input.running_time() + OLED_UPDATE_MS

def set_motors(left_forward: number, left_reverse: number,
               right_forward: number, right_reverse: number):
    # 車板 I2C 位址 0x01。命令 0x02 後接四個馬達 PWM 值。
    command = bytearray(5)
    command[0] = 0x02
    command[1] = left_forward
    command[2] = left_reverse
    command[3] = right_forward
    command[4] = right_reverse
    pins.i2c_write_buffer(0x01, command, False)

def forward():
    set_motors(MOTOR_SPEED, 0, MOTOR_SPEED, 0)
    show_direction(ARROW_UP)

def backward():
    set_motors(0, MOTOR_SPEED, 0, MOTOR_SPEED)
    show_direction(ARROW_DOWN)

def turn_right():
    # 左輪向前、右輪向後，原地右旋。
    set_motors(MOTOR_SPEED, 0, 0, MOTOR_SPEED)
    show_direction(ARROW_RIGHT)

def stop_car():
    set_motors(0, 0, 0, 0)
    show_direction(ARROW_STOP)

def read_distance_cm():
    # 標準 Tiny:bit 車板使用 P16 觸發、P15 讀回波。
    pins.set_pull(DigitalPin.P16, PinPullMode.PULL_NONE)
    pins.digital_write_pin(DigitalPin.P16, 0)
    control.wait_micros(4)
    pins.digital_write_pin(DigitalPin.P16, 1)
    control.wait_micros(10)
    pins.digital_write_pin(DigitalPin.P16, 0)
    echo_us = pins.pulse_in(DigitalPin.P15, PulseValue.HIGH, 29000)
    return Math.floor(echo_us / 58)

def reset_alarm():
    global beep_until, next_beep, beep_interval
    if beep_until > 0:
        music.stop_all_sounds()
    beep_until = 0
    next_beep = 0
    beep_interval = 0

def update_alarm(now: number):
    global next_beep, beep_until, beep_interval
    if not enabled or distance <= 0 or distance >= ALERT_CM:
        reset_alarm()
        return
    # 在 40 cm 以內，距離越短，兩聲之間的時間越短。
    interval = Math.round(150 + distance * 450 / ALERT_CM)
    if beep_interval > 0 and interval < beep_interval:
        next_beep = next_beep - beep_interval + interval
    beep_interval = interval

    if beep_until > 0 and now >= beep_until:
        music.stop_all_sounds()
        beep_until = 0
    if beep_until == 0 and now >= next_beep:
        music.ring_tone(1600)
        beep_until = now + BEEP_MS
        next_beep = now + interval

def update_drive(now: number):
    global phase, phase_until, next_measure
    if not enabled or now < phase_until:
        return
    if phase == WAIT_TO_REVERSE:
        backward()
        phase = REVERSING
        phase_until = now + REVERSE_MS
    elif phase == REVERSING:
        stop_car()
        phase = WAIT_TO_TURN
        phase_until = now + DIRECTION_PAUSE_MS
    elif phase == WAIT_TO_TURN:
        turn_right()
        phase = TURNING
        phase_until = now + TURN_MS
    elif phase == TURNING:
        stop_car()
        phase = RECHECK
        phase_until = now + SETTLE_MS
    elif phase == RECHECK:
        # 轉向結束後重新測距，再決定下一步。
        phase = READY
        next_measure = 0

def measure_and_drive():
    global distance, next_measure, phase, phase_until
    distance = read_distance_cm()
    now = input.running_time()
    next_measure = now + SAMPLE_MS
    if enabled and phase == READY:
        if distance <= 0:
            stop_car()
        elif distance < STOP_CM:
            stop_car()
            phase = WAIT_TO_REVERSE
            phase_until = now + DIRECTION_PAUSE_MS
        else:
            forward()
    serial.write_value("cm", distance)

def on_button_a():
    global enabled, phase, phase_until, distance, next_measure
    if enabled or input.button_is_pressed(Button.B):
        return
    enabled = True
    phase = READY
    phase_until = 0
    distance = 0
    next_measure = 0

def on_button_b():
    global enabled, phase, phase_until, distance
    enabled = False
    phase = READY
    phase_until = 0
    distance = 0
    stop_car()
    reset_alarm()

def on_forever():
    update_drive(input.running_time())
    if input.running_time() >= next_measure:
        measure_and_drive()
    update_alarm(input.running_time())
    update_oled(input.running_time())
    basic.pause(10)

music.set_built_in_speaker_enabled(False)
pins.analog_set_pitch_pin(AnalogPin.P0)
stop_car()
oled_init()
input.on_button_pressed(Button.A, on_button_a)
input.on_button_pressed(Button.B, on_button_b)
basic.forever(on_forever)

# ────────────── 指令與接線說明 ──────────────
# 一、OLED12864 接線
#   本程式以 3.3 V 相容的 SSD1306 I2C 模組為例。
#   OLED SDA → 車板引出的 micro:bit P20，SCL → P19。
#   OLED GND → 車板 GND。VCC 接模組規格允許的 3.3 V 電源。
#   接線前確認車板確實引出 P19/P20，並核對模組排針絲印。
#   使用 5 V 模組時，先確認 I2C 上拉電壓；必要時用電平轉換。
#   OLED_ADDR = 0x3C 是預設 7 位元位址；若模組為 0x3D，改此列。
#   OLED12864 指解析度。SH1106 等其他控制器須配合對應驅動。
#
# 二、顯示與按鍵
#   OLED 顯示整數距離及 CM。--CM 表示暫無有效讀值。
#   停車待命時，OLED 仍會更新測距。
#   5×5 LED 的 ↑ 為前進，↓ 為後退，→ 為原地右旋，× 為停止。
#   A 啟動避障，B 停車、關閉蜂鳴器並維持待命。
#
# 三、主要指令與可調參數
#   pins.pulse_in(..., 29000) 讀超音波回波時間，單位 μs。
#   Math.floor(echo_us / 58) 將回波時間換算成整數 cm。
#   pins.i2c_write_buffer() 經共用 I2C 送資料。
#   車板 0x01 接收馬達指令；OLED_ADDR 接收顯示命令和畫面資料。
#   led.plot() 點亮指定座標，led.unplot() 熄滅指定座標。
#   oled_show_distance() 更新距離字形；OLED_UPDATE_MS 控制刷新間隔。
#   STOP_CM 是避障門檻，低於 20 cm 時停車、短退、原地右旋再重測。
#   ALERT_CM 是蜂鳴器門檻。40 cm 起無聲，越近提示間隔越短。
#   MOTOR_SPEED 是 PWM 值（0–255），不是實際車速。
#   REVERSE_MS、TURN_MS 依實車調整；首次測試請將車輪架高。
#
# 參考資料
#   https://github.com/YahboomTechnology/Tiny-bitLib/blob/master/main.ts
#   https://cdn-shop.adafruit.com/datasheets/SSD1306.pdf
