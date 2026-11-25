# Berry autoexec: watchdog heartbeat CAM (> 10s mất liên lạc -> giữ khóa, nháy LED tím, báo MQTT) (TV2)
import json

class LockerWatchdog
  var cam_offline
  var blink

  def init()
    self.cam_offline = false
    self.blink = false
    # Kiểm tra mỗi 2 giây (không bị phụ thuộc chu kỳ TelePeriod mặc định 300s của Tasmota)
    tasmota.add_cron("*/2 * * * * *", / -> self.on_tick(), "locker_wd")
  end

  def on_hb_age(age_ms)
    if age_ms > 10000
      if !self.cam_offline
        self.cam_offline = true
        tasmota.cmd("Latch 0")
        tasmota.publish("tele/locker_node/ALERT", '{"alert":"CAM_HEARTBEAT_LOST","age_ms":' + str(age_ms) + '}')
      end
    else
      if self.cam_offline
        self.cam_offline = false
        tasmota.cmd("Color 00FF00")
        tasmota.publish("tele/locker_node/ALERT", '{"alert":"CAM_HEARTBEAT_RESTORED"}')
      end
    end
  end

  def on_tick()
    var raw = tasmota.read_sensors()
    if raw != nil
      var data = json.load(raw)
      if data != nil && data.contains("Locker") && data["Locker"].contains("CamHbMs")
        self.on_hb_age(int(data["Locker"]["CamHbMs"]))
      end
    end

    if self.cam_offline
      self.blink = !self.blink
      tasmota.cmd(self.blink ? "Color 800080" : "Color 180018")
    end
  end
end

locker_wd = LockerWatchdog()
tasmota.add_driver(locker_wd)
