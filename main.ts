//  Yahboom Tiny:bit 標準款 + micro:bit V2
//  在 Microsoft MakeCode 的 Python 頁籤貼上整份程式。
//  使用 MakeCode 內建 API 與原廠車板 I2C 指令，無須安裝擴充套件。
//  A 啟動，B 停車。OLED 顯示距離，5×5 LED 顯示行進方向。
//  OLED 預設 SSD1306 128×64、I2C 0x3C，接線與指令說明見檔尾。
//  車板指令參考：https://github.com/YahboomTechnology/Tiny-bitLib/blob/master/main.ts
let MOTOR_SPEED = 75
let STOP_CM = 20
let ALERT_CM = 40
let REVERSE_MS = 300
let TURN_MS = 360
let DIRECTION_PAUSE_MS = 70
let SETTLE_MS = 120
let SAMPLE_MS = 60
let BEEP_MS = 55
let OLED_ADDR = 0x3C
let OLED_UPDATE_MS = 200
let OLED_X = 19
let OLED_FIRST_PAGE = 2
let ARROW_STOP = 0
let ARROW_UP = 1
let ARROW_DOWN = 2
let ARROW_RIGHT = 3
let READY = 0
let WAIT_TO_REVERSE = 1
let REVERSING = 2
let WAIT_TO_TURN = 3
let TURNING = 4
let RECHECK = 5
let enabled = false
let phase = READY
let phase_until = 0
let next_measure = 0
let distance = 0
let next_beep = 0
let beep_until = 0
let beep_interval = 0
let last_arrow = -1
let last_oled_cm = -1
let next_oled_refresh = 0
//  5×7 字形，每列是 5 個直欄的點陣資料。順序為 0–9、C、M、橫線與空白。
let OLED_FONT = [62, 65, 65, 65, 62, 0, 66, 127, 64, 0, 98, 81, 73, 73, 70, 34, 65, 73, 73, 54, 24, 20, 18, 127, 16, 47, 73, 73, 73, 49, 62, 73, 73, 73, 50, 1, 113, 9, 5, 3, 54, 73, 73, 73, 54, 38, 73, 73, 73, 62, 62, 65, 65, 65, 34, 127, 2, 12, 2, 127, 8, 8, 8, 8, 8, 0, 0, 0, 0, 0]
function show_direction(direction: number) {
    let rows: number[];
    
    if (direction == last_arrow) {
        return
    }
    
    last_arrow = direction
    //  每個數字代表一橫列。最低位對應最左側 LED。
    if (direction == ARROW_UP) {
        rows = [4, 14, 21, 4, 4]
    } else if (direction == ARROW_DOWN) {
        rows = [4, 4, 21, 14, 4]
    } else if (direction == ARROW_RIGHT) {
        rows = [4, 8, 31, 8, 4]
    } else {
        rows = [17, 10, 4, 10, 17]
    }
    
    //  停車顯示 ×
    for (let y = 0; y < 5; y++) {
        for (let x = 0; x < 5; x++) {
            if ((rows[y] & 1 << x) != 0) {
                led.plot(x, y)
            } else {
                led.unplot(x, y)
            }
            
        }
    }
}

function oled_commands(commands: any[]) {
    let command_count = 0
    for (let command of commands) {
        command_count += 1
    }
    let packet = control.createBuffer(command_count + 1)
    packet[0] = 0x00
    //  第一個位元組標記後續資料為 OLED 命令。
    for (let i = 0; i < command_count; i++) {
        packet[i + 1] = commands[i]
    }
    pins.i2cWriteBuffer(OLED_ADDR, packet, false)
}

function oled_position(page: number, column: number) {
    //  SSD1306 Page Addressing：一頁有 8 列像素。
    oled_commands([0xB0 + page, column & 15, 0x10 + (column >> 4)])
}

function oled_init() {
    oled_commands([0xAE, 0xD5, 0x80, 0xA8, 0x3F, 0xD3, 0x00, 0x40, 0x8D, 0x14, 0x20, 0x02, 0xA1, 0xC8, 0xDA, 0x12, 0x81, 0x8F, 0xD9, 0xF1, 0xDB, 0x40, 0xA4, 0xA6, 0x2E])
    let blank = control.createBuffer(33)
    blank[0] = 0x40
    //  控制位元組：後面是畫面資料。
    for (let page = 0; page < 8; page++) {
        oled_position(page, 0)
        for (let chunk = 0; chunk < 4; chunk++) {
            pins.i2cWriteBuffer(OLED_ADDR, blank, false)
        }
    }
    oled_commands([0xAF])
}

function oled_show_distance(value: number) {
    let packet: Buffer;
    let out: number;
    let char_index: number;
    let char_column: any;
    let pixel_byte: number;
    let original: number;
    let glyph_row: number;
    //  右對齊三位數，後面固定顯示 CM。讀值無效時顯示 --CM。
    let symbols = [13, 12, 12, 10, 11]
    if (value > 0) {
        symbols[0] = 13
        symbols[1] = 13
        symbols[2] = value % 10
        if (value >= 10) {
            symbols[1] = Math.floor(value / 10) % 10
        }
        
        if (value >= 100) {
            symbols[0] = Math.floor(value / 100) % 10
        }
        
    }
    
    //  字形放大 3 倍。每頁 90 欄，分成三包，每包送 30 欄。
    for (let page_offset = 0; page_offset < 3; page_offset++) {
        oled_position(OLED_FIRST_PAGE + page_offset, OLED_X)
        packet = control.createBuffer(31)
        packet[0] = 0x40
        out = 1
        for (let column = 0; column < 30; column++) {
            char_index = Math.floor(column / 6)
            char_column = column % 6
            pixel_byte = 0
            if (char_column < 5) {
                original = OLED_FONT[symbols[char_index] * 5 + char_column]
                for (let bit = 0; bit < 8; bit++) {
                    glyph_row = Math.floor((page_offset * 8 + bit) / 3)
                    if (glyph_row < 7 && (original & 1 << glyph_row) != 0) {
                        pixel_byte = pixel_byte | 1 << bit
                    }
                    
                }
            }
            
            for (let repeat = 0; repeat < 3; repeat++) {
                packet[out] = pixel_byte
                out += 1
            }
            if (out == 31) {
                pins.i2cWriteBuffer(OLED_ADDR, packet, false)
                out = 1
            }
            
        }
    }
}

function update_oled(now: number) {
    
    if (now >= next_oled_refresh && distance != last_oled_cm) {
        oled_show_distance(distance)
        last_oled_cm = distance
        next_oled_refresh = input.runningTime() + OLED_UPDATE_MS
    }
    
}

function set_motors(left_forward: number, left_reverse: number, right_forward: number, right_reverse: number) {
    //  車板 I2C 位址 0x01。命令 0x02 後接四個馬達 PWM 值。
    let command = control.createBuffer(5)
    command[0] = 0x02
    command[1] = left_forward
    command[2] = left_reverse
    command[3] = right_forward
    command[4] = right_reverse
    pins.i2cWriteBuffer(0x01, command, false)
}

function forward() {
    set_motors(MOTOR_SPEED, 0, MOTOR_SPEED, 0)
    show_direction(ARROW_UP)
}

function backward() {
    set_motors(0, MOTOR_SPEED, 0, MOTOR_SPEED)
    show_direction(ARROW_DOWN)
}

function turn_right() {
    //  左輪向前、右輪向後，原地右旋。
    set_motors(MOTOR_SPEED, 0, 0, MOTOR_SPEED)
    show_direction(ARROW_RIGHT)
}

function stop_car() {
    set_motors(0, 0, 0, 0)
    show_direction(ARROW_STOP)
}

function read_distance_cm(): number {
    //  標準 Tiny:bit 車板使用 P16 觸發、P15 讀回波。
    pins.setPull(DigitalPin.P16, PinPullMode.PullNone)
    pins.digitalWritePin(DigitalPin.P16, 0)
    control.waitMicros(4)
    pins.digitalWritePin(DigitalPin.P16, 1)
    control.waitMicros(10)
    pins.digitalWritePin(DigitalPin.P16, 0)
    let echo_us = pins.pulseIn(DigitalPin.P15, PulseValue.High, 29000)
    return Math.floor(echo_us / 58)
}

function reset_alarm() {
    
    if (beep_until > 0) {
        music.stopAllSounds()
    }
    
    beep_until = 0
    next_beep = 0
    beep_interval = 0
}

function update_alarm(now: number) {
    
    if (!enabled || distance <= 0 || distance >= ALERT_CM) {
        reset_alarm()
        return
    }
    
    //  在 40 cm 以內，距離越短，兩聲之間的時間越短。
    let interval = Math.round(150 + distance * 450 / ALERT_CM)
    if (beep_interval > 0 && interval < beep_interval) {
        next_beep = next_beep - beep_interval + interval
    }
    
    beep_interval = interval
    if (beep_until > 0 && now >= beep_until) {
        music.stopAllSounds()
        beep_until = 0
    }
    
    if (beep_until == 0 && now >= next_beep) {
        music.ringTone(1600)
        beep_until = now + BEEP_MS
        next_beep = now + interval
    }
    
}

function update_drive(now: number) {
    
    if (!enabled || now < phase_until) {
        return
    }
    
    if (phase == WAIT_TO_REVERSE) {
        backward()
        phase = REVERSING
        phase_until = now + REVERSE_MS
    } else if (phase == REVERSING) {
        stop_car()
        phase = WAIT_TO_TURN
        phase_until = now + DIRECTION_PAUSE_MS
    } else if (phase == WAIT_TO_TURN) {
        turn_right()
        phase = TURNING
        phase_until = now + TURN_MS
    } else if (phase == TURNING) {
        stop_car()
        phase = RECHECK
        phase_until = now + SETTLE_MS
    } else if (phase == RECHECK) {
        //  轉向結束後重新測距，再決定下一步。
        phase = READY
        next_measure = 0
    }
    
}

function measure_and_drive() {
    
    distance = read_distance_cm()
    let now = input.runningTime()
    next_measure = now + SAMPLE_MS
    if (enabled && phase == READY) {
        if (distance <= 0) {
            stop_car()
        } else if (distance < STOP_CM) {
            stop_car()
            phase = WAIT_TO_REVERSE
            phase_until = now + DIRECTION_PAUSE_MS
        } else {
            forward()
        }
        
    }
    
    serial.writeValue("cm", distance)
}

music.setBuiltInSpeakerEnabled(false)
pins.analogSetPitchPin(AnalogPin.P0)
stop_car()
oled_init()
input.onButtonPressed(Button.A, function on_button_a() {
    
    if (enabled || input.buttonIsPressed(Button.B)) {
        return
    }
    
    enabled = true
    phase = READY
    phase_until = 0
    distance = 0
    next_measure = 0
})
input.onButtonPressed(Button.B, function on_button_b() {
    
    enabled = false
    phase = READY
    phase_until = 0
    distance = 0
    stop_car()
    reset_alarm()
})
basic.forever(function on_forever() {
    update_drive(input.runningTime())
    if (input.runningTime() >= next_measure) {
        measure_and_drive()
    }
    
    update_alarm(input.runningTime())
    update_oled(input.runningTime())
    basic.pause(10)
})
