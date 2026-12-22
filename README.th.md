<p align="center"><img src="assets/picamvision_128.png" width="96" alt=""></p>

<h1 align="center">PiCamVision</h1>

<p align="center"><b>แอพถ่ายภาพ/วิดีโอใช้ง่าย สำหรับกล้อง Raspberry Pi ทุกรุ่น</b><br>
ภาพนิ่ง · วิดีโอ · ไทม์แลปส์ – อัตโนมัติทั้งหมดหรือปรับเองทุกค่า – ไม่ต้องพิมพ์คำสั่ง</p>

<p align="center">
<a href="https://github.com/myelosoft/PiCamVision/actions/workflows/tests.yml"><img alt="Host tests" src="https://github.com/myelosoft/PiCamVision/actions/workflows/tests.yml/badge.svg"></a>
<a href="CHANGELOG.md"><img alt="Release" src="https://img.shields.io/badge/release-v1.0.1-2EA8FF"></a>
<a href="LICENSE"><img alt="Licence" src="https://img.shields.io/badge/licence-MIT-blue"></a>
<a href="https://www.raspberrypi.com/documentation/accessories/camera.html"><img alt="Raspberry Pi" src="https://img.shields.io/badge/Raspberry%20Pi-5%20%C2%B7%204%20%C2%B7%203%20%C2%B7%20Zero%202%20W-C51A4A?logo=raspberrypi&logoColor=white"></a>
<a href="https://github.com/raspberrypi/picamera2"><img alt="Picamera2" src="https://img.shields.io/badge/Picamera2-libcamera-1a1a2e"></a>
<a href="https://myelosoft.github.io/PiCamVision/"><img alt="Website" src="https://img.shields.io/badge/website-myelosoft.github.io-0f1419"></a>
</p>

<p align="center">
<a href="https://myelosoft.github.io/PiCamVision/">เว็บไซต์</a> ·
<a href="docs/manual/MANUAL_TH.md">คู่มือการใช้งาน</a> ·
<a href="README.md">English</a> ·
<a href="CHANGELOG.md">บันทึกการเปลี่ยนแปลง</a> ·
<a href="https://github.com/myelosoft/PiCamVision/issues/new/choose">ส่งความเห็น</a>
</p>

<p align="center"><img src="docs/assets/img/main_th.png" width="760" alt="หน้าจอหลัก PiCamVision"></p>

PiCamVision เป็นแอพเดสก์ท็อปสำหรับกล้อง Raspberry Pi ฟรีและเปิดซอร์ส (MIT) ใช้ง่ายกว่า `rpicam-still` / `rpicam-vid`
สำหรับมือใหม่ และละเอียดพอสำหรับงานวิจัย ห้องแล็บใช้เก็บภาพและ dataset ที่มีค่ากล้องคงที่ได้
(เป็นแอพพี่น้องของ CiliaScope แอพนับโปรโตซัว)

## ความสามารถหลัก

- **กล้องทุกตัวที่ libcamera มองเห็น:** Camera Module 1, 2 (IMX219/IMX355), 3 (ปกติ/Wide/NoIR), HQ Camera,
  Global Shutter, AI Camera และกล้องผู้ผลิตอื่น แอพอ่านค่าที่ปรับได้และโหมดเซนเซอร์จากกล้องเอง
- **อัตโนมัติด้วยสวิตช์เดียว หรือปรับเองทุกค่า:** ชัตเตอร์ (ยาวได้ถึงขีดจำกัดเซนเซอร์ ~11 นาทีบน HQ Camera), เกน/ISO, EV,
  การวัดแสง, สมดุลแสงขาว, โฟกัสอัตโนมัติ/ตำแหน่งเลนส์, คอนทราสต์, ความอิ่มสี, ความคมชัด, ลดสัญญาณรบกวน, HDR (Pi 5),
  กลับภาพ, ซูมดิจิทัล, ไฟล์ปรับจูนอื่น (HQ *scientific*, NoIR)
- **ล็อกค่าแสงและสีตอนนี้** – ทุกภาพใน dataset ได้ค่ากล้องเท่ากัน
- **ปรับพื้นหลังให้สม่ำเสมอ (ไม่บังคับ)** – แก้ขอบภาพมืดหรืออมสีจากกล้องจุลทรรศน์ ปิดไว้เป็นค่าเริ่มต้น
- **ภาพนิ่ง:** JPEG, PNG, TIFF, BMP, DNG (RAW), JPEG + DNG · **วิดีโอ:** MP4/MKV (H.264), H.264 ดิบ,
  AVI/MKV (MJPEG), MJPEG ดิบ · **ไทม์แลปส์** พร้อมสร้าง MP4 อัตโนมัติ
- **ไฟล์พร้อมทำ dataset:** ชื่อไฟล์ `PREFIX_SAMPLE_วันที่_เวลา_0001`, ไฟล์ JSON คู่ทุกภาพเก็บค่ากล้องและ metadata
  ทั้งหมด และ `captures.csv` ในทุกโฟลเดอร์
- **ตัวช่วยบนภาพสด:** ฮิสโตแกรม มาตรวัดโฟกัส ไฮไลต์ขอบที่ชัด เส้นช่วย แถบข้อมูล
- **จอทุกขนาด:** ตั้งแต่จอสัมผัส 800×480 ถึงจอ 4K รองรับจอแนวตั้ง ปรับขนาดตัวอักษรและปุ่มได้
- **จอสัมผัส เมาส์ และคีย์บอร์ด:** คีย์ลัด, หมุนล้อเมาส์เพื่อซูม, เมนูคลิกขวา, ล้อเมาส์ไม่เปลี่ยนค่าโดยไม่ตั้งใจ
- ชุดค่า (preset), แกลเลอรี, ภาษาไทย/อังกฤษ และ **กล้องจำลอง** ให้ลองโดยไม่ต้องมีฮาร์ดแวร์

## ติดตั้ง (Raspberry Pi OS Bookworm หรือใหม่กว่า)

```bash
git clone https://github.com/myelosoft/PiCamVision.git
cd PiCamVision
bash install.sh            # ตัวเลือก: --dir PATH  --autostart  --yes  --no-apt
```

จากนั้นเปิด **PiCamVision** จากเมนู หรือ:

```bash
~/PiCamVision/run.sh               # กล้องจริง
~/PiCamVision/run.sh --demo        # ไม่ต้องมีกล้อง (ใช้บนคอมพิวเตอร์ Linux ทั่วไปได้)
~/PiCamVision/run.sh --camera 1 --lang th --fullscreen
```

ภาพเก็บที่ `~/PiCamVision_data/YYYY-MM-DD/` · การตั้งค่า `~/.config/picamvision.json` · log `~/.picamvision.log`
ถอนการติดตั้ง: `bash ~/PiCamVision/uninstall.sh` (ภาพไม่ถูกลบ)

วิธีใช้ละเอียดทุกการตั้งค่าและการแก้ปัญหา: **[คู่มือการใช้งาน](docs/manual/MANUAL_TH.md)**
(หรือบน[เว็บไซต์](https://myelosoft.github.io/PiCamVision/manual/th/))

## คีย์ลัด

| ปุ่ม | การทำงาน | ปุ่ม | การทำงาน |
|---|---|---|---|
| Space / Enter | ถ่ายภาพ / เริ่ม-หยุด | A | เปิด/ปิดอัตโนมัติ |
| 1 · 2 · 3 | ภาพนิ่ง · วิดีโอ · ไทม์แลปส์ | L | ล็อกค่าแสงและสี |
| F | โฟกัสตอนนี้ | + / − / 0 | ซูม |
| G / O | แกลเลอรี / โฟลเดอร์ | H | ซ่อน/แสดงแผงตั้งค่า |
| F11 / Esc | เต็มจอ / ย้อนกลับ | F1 | รายการคีย์ลัด |

## ทดสอบกับฮาร์ดแวร์ของคุณและส่งความเห็น

```bash
python3 tools/pcv_hwtest.py --gui --ask     # --quick ใช้ 1-2 นาที, --full ทดสอบแบบยาว
```

สคริปต์จะตรวจภาพสด, ค่าที่ตั้งถึงเซนเซอร์จริงหรือไม่, ภาพและวิดีโอทุกชนิดไฟล์ (นับเฟรม ขนาด และอัตราเฟรมด้วย ffprobe),
โฟกัสอัตโนมัติ, การเปิดรับแสงนาน, ไฟล์ปรับจูน, การทำงานของแอพเอง (ภาพ/JSON/CSV/วิดีโอ/ไทม์แลปส์) และหน้าต่างแอพ
แล้วสร้าง `report.md` และไฟล์เล็ก `picamvision_hwtest_<ชื่อเครื่อง>_<วันที่>.tar.gz`
เปิด issue ด้วยแบบฟอร์ม **Hardware test report** แล้วแนบไฟล์นี้ ดู[คู่มือหัวข้อ 21](docs/manual/MANUAL_TH.md#s21)

## สำหรับนักพัฒนา

ดูผังโค้ดและวิธีรันชุดทดสอบใน [README ภาษาอังกฤษ](README.md#for-developers) (ทดสอบได้บนคอมพิวเตอร์ Linux ทั่วไปโดยไม่ต้องมีกล้อง)
อย่าติดตั้ง `opencv-python` (ที่มี Qt) คู่กับ PyQt5 บน Pi ให้ใช้ `python3-opencv` จาก apt

## เครดิตและสัญญาอนุญาต

Engineered by **Dr. Natthakorn Kasamsumran (NKR)**, Embedded Systems and IC Design (ESID) Research
Laboratory, Department of Electrical Engineering, Faculty of Engineering, Chulalongkorn University.

สร้างบน [Picamera2](https://github.com/raspberrypi/picamera2) และ libcamera ของ Raspberry Pi · ได้แนวคิดจาก
RPiCamGUI (Gordon999), raspiCam (Lillifee) และ RPi_Cam_Web_Interface (Silvan Melchior, Robert Tidey) –
ทั้งหมดเป็น MIT ไม่ได้คัดลอกโค้ด

[MIT License](LICENSE) · Raspberry Pi เป็นเครื่องหมายการค้าของ Raspberry Pi Ltd. โครงการนี้ไม่มีความเกี่ยวข้องหรือได้รับการรับรองจาก Raspberry Pi Ltd.
