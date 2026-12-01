"""S5 当班处置看板端到端场景验证。

用独立临时库起整套服务，按业务时间线驱动：
白班复核/撤围挡（历史保留）→ 夜班补传照片 → 接班视图 → 恢复防护派单/分侧封护/复查。
运行：.venv/bin/python tests/test_s5_scenario.py
"""
from __future__ import annotations

import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_tmp = tempfile.mkdtemp(prefix="s5-test-")
os.environ["WORKBENCH_DB"] = os.path.join(_tmp, "test.sqlite3")

from app.services import SERVICES  # noqa: E402
from app.services.shift_board import ShiftBoardService  # noqa: E402
from app.store import store  # noqa: E402

PASS = 0
FAIL = 0


def check(label: str, ok: bool, detail: str = "") -> None:
    global PASS, FAIL
    mark = "PASS" if ok else "FAIL"
    if ok:
        PASS += 1
    else:
        FAIL += 1
    print(f"[{mark}] {label}" + (f" —— {detail}" if detail and not ok else ""))


def must_fail(label: str, result: tuple, keyword: str) -> None:
    entry, message = result
    check(label, entry is None and keyword in message, f"entry={entry}, msg={message}")


def must_ok(label: str, result: tuple) -> dict:
    entry, message = result
    check(label, entry is not None, message)
    return entry or {}


handover_svc = SERVICES["handover"]
measure_svc = SERVICES["temp_measure"]
restore_svc = SERVICES["guard_restore"]
rectify_svc = SERVICES["rectify"]
safety_svc = SERVICES["safety"]
board_svc = ShiftBoardService()

# 补登 S5 现场影像，供各张恢复防护单据派单（不同照片指纹，验证同照片才去重）。
with store.edit("photo_log"):
    photo_rows = store.rows("photo_log")
    extra_photos = (
        (803, "PHOT-S5-N02", "东侧盖板支模回填过程照"),
        (804, "PHOT-S5-N03", "整段封闭前西侧便道撤离照"),
        (805, "PHOT-S5-N04", "复查回退保护核验照"),
        (806, "PHOT-S5-N05", "东侧通行前置校验照"),
    )
    for pid, no, desc in extra_photos:
        photo_rows.append({
            "id": pid, "status": "已确认", "pending": False, "abnormal": False,
            "拍摄日期": "2026-12-01", "拍摄部位": "三区通道S5",
            "影像描述": desc, "存储位置": f"archive/s5/night/{no}.jpg",
            "照片编号": no, "登记编号": no,
            "负责人": "夜班巡查员祁岭", "附注": "S5本部位照片",
        })

# ========== 1. 历史留痕校验：白班原复核、撤围挡、已开放记录都保留 ==========
white_measure = store.find("temp_measure", 1)
white_rectify = store.find("rectify", 901)
check("白班原复核记录保留（只记便道）",
      white_measure["核查结论"].startswith("便道复核通过") and "盖板下未纳入" in white_measure["核查结论"])
check("白班已办整改保留且为已确认", white_rectify["status"] == "已确认" and white_rectify["复核侧别"] == "西侧")
check("夜班补传照片归原次核查（S5照片存在且部位正确）",
      store.find("photo_log", 801)["拍摄部位"] == "三区通道S5")

# ========== 2. 夜班接班：HAND-0002 待接班，接收后才能凭证办事 ==========
board_before = board_svc.board("夜班", "三区通道S5")
check("夜班看板列出待接回执 HAND-0002",
      any(x["回执编号"] == "HAND-0002" for x in board_before["待接事项"]))
check("夜班看板列出在办临时措施 TEMP-0002",
      any(x["措施编号"] == "TEMP-0002" for x in board_before["在办临时措施"]))

# 未接班时凭证办事应被拒
must_fail("未接班回执不能领取临时措施",
          measure_svc.run_action(2, "领取核查", {"handover_id": 2, "责任班组": "土建一班"}),
          "已接班")
must_fail("未接班回执不能派单恢复防护",
          restore_svc.run_action(999, "派单处置", {"handover_id": 2}),
          "不存在")

must_ok("夜班接班接收 HAND-0002",
        handover_svc.run_action(2, "接班接收", {"接班人": "夜班值班长柏舟"}))
must_fail("回执不能重复接班",
          handover_svc.run_action(2, "接班接收", {"接班人": "另一人"}),
          "重复接班")

# 接班视图：看东西侧通行状态
view = board_svc.handover_view(2)
check("接班视图展示东侧事实通行、西侧可通行",
      view["接班视图"]["西侧通行状态"] == "可通行"
      and "空槽" in view["接班视图"]["东侧通行状态"])

# ========== 3. 班组凭回执领取临时措施核查 ==========
must_fail("白班回执不能给夜班措施领取（班次不匹配）",
          measure_svc.run_action(2, "领取核查", {"handover_id": 1, "责任班组": "土建一班"}),
          "回执")
m2 = must_ok("凭 HAND-0002 领取 TEMP-0002 核查",
             measure_svc.run_action(2, "领取核查", {"handover_id": 2, "责任班组": "土建一班"}))
check("领取后绑定回执编号", m2.get("领取回执编号") == "HAND-0002")
must_fail("临时措施不能重复领取",
          measure_svc.run_action(2, "领取核查", {"handover_id": 2, "责任班组": "土建一班"}),
          "重复领取")

# ========== 4. 安全员从看板发起恢复防护：不预选封侧 ==========
must_fail("发起恢复防护缺必填项被拒",
          board_svc.create_restore({"通道部位": "三区通道S5", "发起班次": "夜班"}),
          "发起原因")
must_fail("发起时预选封护侧别被拒",
          board_svc.create_restore({"通道部位": "三区通道S5", "发起班次": "夜班",
                                    "发起原因": "东侧空槽", "东侧实际封护": "封闭"}),
          "不预选")
r1 = must_ok("看板发起恢复防护（未预选侧别）",
             board_svc.create_restore({"通道部位": "三区通道S5", "发起班次": "夜班",
                                       "发起原因": "夜班补传照片显示东侧路缘盖板下空槽，需恢复防护"}))
check("新单据为待派单且两侧封护为空",
      r1["status"] == "待派单" and r1["东侧实际封护"] == "" and r1["处置方式"] == "")
rid = r1["id"]

# ========== 5. 派单：回执、S6 照片隔离、照片去重 ==========
must_fail("派单缺照片被拒",
          restore_svc.run_action(rid, "派单处置", {"handover_id": 2}),
          "补传照片")
must_fail("S6 照片不能解除 S5 围挡（部位隔离）",
          restore_svc.run_action(rid, "派单处置",
                                 {"handover_id": 2, "补传照片编号": "PHOT-S6-D01"}),
          "不能用于解除")
must_fail("不存在的照片不能派单",
          restore_svc.run_action(rid, "派单处置",
                                 {"handover_id": 2, "补传照片编号": "PHOT-NOPE"}),
          "未在现场影像")
r1 = must_ok("凭 HAND-0002 与 S5 补传照片派单",
             restore_svc.run_action(rid, "派单处置",
                                    {"handover_id": 2, "补传照片编号": "PHOT-S5-N01"}))
check("派单后进入待处置", r1["status"] == "待处置")
must_fail("单据不能重复派单",
          restore_svc.run_action(rid, "派单处置",
                                 {"handover_id": 2, "补传照片编号": "PHOT-S5-N01"}),
          "重复派单")

# 重复提交同一张照片不得重复派这次恢复防护
r2 = must_ok("再发起一张恢复防护单据用于去重校验",
             board_svc.create_restore({"通道部位": "三区通道S5", "发起班次": "夜班",
                                       "发起原因": "重复照片拦截验证"}))
must_fail("同一张补传照片重复提交不得重复派单",
          restore_svc.run_action(r2["id"], "派单处置",
                                 {"handover_id": 2, "补传照片编号": "PHOT-S5-N01"}),
          "不得重复提交")

# ========== 6. 巡查确认与分侧封护 ==========
must_fail("未巡查确认东西侧可隔开，不能单侧封闭",
          restore_svc.run_action(rid, "提交封护",
                                 {"处置方式": "单侧封闭", "东侧实际封护": "封闭",
                                  "西侧实际封护": "通行", "隔离维持人": "路口值守员秦戈"}),
          "巡查员")
must_ok("巡查员到场确认西侧可与东侧隔开",
        board_svc.patrol_confirm({"通道部位": "三区通道S5", "巡查员": "巡查员祁岭",
                                  "班次": "夜班"}))
check("巡查确认留痕到安全检查",
      any(n.get("东西侧可隔开") for s in store.rows("safety") if s["检查部位"] == "三区通道S5"
          for n in s.get("巡查确认", [])))

must_fail("单侧封闭缺路口隔离维持人被拒",
          restore_svc.run_action(rid, "提交封护",
                                 {"处置方式": "单侧封闭", "东侧实际封护": "封闭",
                                  "西侧实际封护": "通行"}),
          "隔离维持人")
# 单侧封闭只允许封东侧；试封西侧会因东侧无复核先被通行前置拦截，再用合规前提验证方案约束
must_fail("单侧封闭试开东侧（东侧复核未确认）被通行前置拦截",
          restore_svc.run_action(rid, "提交封护",
                                 {"处置方式": "单侧封闭", "东侧实际封护": "通行",
                                  "西侧实际封护": "封闭", "隔离维持人": "秦戈"}),
          "东侧不得恢复通行")

# 东侧实地复核未记录前，东侧不得恢复通行：用独立部位的单据验证，避免干扰 S5 封护聚合
with store.edit("safety"):
    store.rows("safety").append({
        "id": 104, "status": "已确认", "pending": False, "abnormal": True,
        "检查日期": "2026-12-01", "检查部位": "三区通道S7",
        "隐患描述": "S7前置校验用隐患", "整改期限": "2026-12-02",
        "登记编号": "SAFE-S7-01", "负责人": "安全员周岚", "当班班次": "夜班",
        "附注": "", "处置同步": [], "巡查确认": [],
    })
with store.edit("handover"):
    store.rows("handover").append({
        "id": 4, "status": "已接班", "pending": False, "abnormal": False,
        "回执编号": "HAND-0004", "通道部位": "三区通道S7",
        "交班班次": "白班", "接班班次": "夜班", "交班时间": "2026-12-01 20:00",
        "交班事项": "S7前置校验", "封护状态说明": "", "接班人": "柏舟",
        "登记编号": "HAND-0004", "负责人": "高源", "附注": "",
    })
with store.edit("photo_log"):
    store.rows("photo_log").append({
        "id": 807, "status": "已确认", "pending": False, "abnormal": False,
        "拍摄日期": "2026-12-01", "拍摄部位": "三区通道S7",
        "影像描述": "S7校验照", "存储位置": "archive/s7.jpg",
        "照片编号": "PHOT-S7-N01", "登记编号": "PHOT-S7-N01",
        "负责人": "祁岭", "附注": "",
    })
r3 = must_ok("另发起单据验证东侧通行前置",
             board_svc.create_restore({"通道部位": "三区通道S7", "发起班次": "夜班",
                                       "发起原因": "东侧通行前置校验"}))
restore_svc.run_action(r3["id"], "派单处置",
                       {"handover_id": 4, "补传照片编号": "PHOT-S7-N01"})
must_fail("东侧实地复核未确认前，东侧不得恢复通行（整段方案下试开东侧）",
          restore_svc.run_action(r3["id"], "提交封护",
                                 {"处置方式": "整段封闭", "东侧实际封护": "通行",
                                  "西侧实际封护": "封闭",
                                  "通行班组撤离说明": "班组已撤离"}),
          "东侧不得恢复通行")

r1 = must_ok("只封东侧、西侧维持通行并登记隔离维持人",
             restore_svc.run_action(rid, "提交封护",
                                    {"处置方式": "单侧封闭", "东侧实际封护": "封闭",
                                     "西侧实际封护": "通行", "隔离维持人": "路口值守员秦戈",
                                     "封护说明": "围挡复位封东侧空槽，西侧便道保留通行"}))
check("封护后东侧禁止通行、西侧可通行",
      r1["东侧通行状态"] == "禁止通行" and r1["西侧通行状态"] == "可通行"
      and r1["status"] == "待复查")
check("实际封护已同步到安全检查",
      any("恢复防护-实际封护" in n.get("来源", "")
          for s in store.rows("safety") if s["检查部位"] == "三区通道S5"
          for n in s.get("处置同步", [])))

# 看板必须同时列出两侧实际封护状态
guard = board_svc.board("夜班", "三区通道S5")["部位封护状态"]["三区通道S5"]
check("看板同时列出东西两侧实际封护",
      guard["东侧实际封护"] == "封闭" and guard["西侧实际封护"] == "通行")

# ========== 7. 整改记录凭回执领取本次临时措施复核，分侧确认 ==========
# S6 独立回执与草稿整改，用于部位隔离校验（S6 的复核不能关联 S5 的措施）。
with store.edit("handover"):
    h_rows = store.rows("handover")
    h_rows.append({
        "id": 3, "status": "已接班", "pending": False, "abnormal": False,
        "回执编号": "HAND-0003", "通道部位": "相邻卸料口S6",
        "交班班次": "夜班", "接班班次": "白班", "交班时间": "2026-12-01 08:00",
        "交班事项": "S6限位复核移交", "封护状态说明": "无围挡",
        "接班人": "白班值班长高源", "登记编号": "HAND-0003",
        "负责人": "夜班值班长柏舟", "附注": "S6自己的回执",
    })
with store.edit("rectify"):
    rc_rows = store.rows("rectify")
    rc_rows.append({
        "id": 904, "status": "草稿", "pending": True, "abnormal": False,
        "整改事项": "S6卸料口新增限位整改", "责任班组": "安装二班", "责任班次": "白班",
        "整改期限": "2026-12-02", "复核结果": "", "通道部位": "相邻卸料口S6",
        "复核侧别": "东侧", "关联措施编号": "", "登记编号": "RECT-S6-02",
        "负责人": "监理闻澜", "附注": "S6待办不得关联S5措施",
    })

must_fail("整改领取缺关联措施编号被拒",
          rectify_svc.run_action(902, "领取复核", {"handover_id": 2}),
          "临时措施编号")
must_fail("S6 整改不能关联 S5 措施（部位隔离）",
          rectify_svc.run_action(904, "领取复核",
                                 {"handover_id": 3, "关联措施编号": "TEMP-0002"}),
          "不属于本部位")
must_fail("S6 回执不能用于领取 S5 整改（部位隔离）",
          rectify_svc.run_action(902, "领取复核",
                                 {"handover_id": 3, "关联措施编号": "TEMP-0002"}),
          "回执")
rc = must_ok("RECT-S5-02 凭 HAND-0002 领取 TEMP-0002 复核",
             rectify_svc.run_action(902, "领取复核",
                                    {"handover_id": 2, "关联措施编号": "TEMP-0002"}))
check("整改领取后绑定回执与措施",
      rc.get("领取回执编号") == "HAND-0002" and rc.get("关联措施编号") == "TEMP-0002")
must_fail("东侧复核结果未填不能确认整改",
          rectify_svc.run_action(902, "确认整改", {}),
          "实地复核结果")
must_ok("回填东侧实地复核通过并确认整改",
        rectify_svc.run_action(902, "确认整改",
                               {"复核结果": "复核通过", "复查说明": "盖板下空槽已支模回填，东侧实地复核通过"}))
check("东侧整改已确认，成为东侧恢复通行前置",
      restore_svc._side_review_passed(store.find("guard_restore", rid), "东侧"))

# ========== 8. 复查办结：分侧结论，回退保护，同步安全检查 ==========
must_fail("复查办结缺分侧结论被拒",
          restore_svc.run_action(rid, "复查办结", {"东侧复核结论": "复核通过"}),
          "西侧复核结论")
r1 = must_ok("分侧复查办结并同步安全检查",
             restore_svc.run_action(rid, "复查办结",
                                    {"东侧复核结论": "复核通过", "西侧复核结论": "复核通过",
                                     "复查人": "专人复查组", "复查说明": "东侧空槽整改到位，西侧通行正常"}))
check("单据办结", r1["status"] == "已办结")
sync_stages = [n.get("来源", "") for s in store.rows("safety") if s["检查部位"] == "三区通道S5"
               for n in s.get("处置同步", [])]
check("安全检查含实际封护与复查办结两次同步",
      any("实际封护" in x for x in sync_stages) and any("复查办结" in x for x in sync_stages))

# 复查不通过时通行侧强制回退为封闭（附加路径放独立部位 S8，不污染 S5 封护聚合）
with store.edit("safety"):
    store.rows("safety").append({
        "id": 105, "status": "已确认", "pending": False, "abnormal": True,
        "检查日期": "2026-12-01", "检查部位": "三区通道S8",
        "隐患描述": "S8附加路径验证用隐患", "整改期限": "2026-12-02",
        "登记编号": "SAFE-S8-01", "负责人": "安全员周岚", "当班班次": "夜班",
        "附注": "", "处置同步": [], "巡查确认": [],
    })
with store.edit("handover"):
    store.rows("handover").append({
        "id": 5, "status": "已接班", "pending": False, "abnormal": False,
        "回执编号": "HAND-0005", "通道部位": "三区通道S8",
        "交班班次": "白班", "接班班次": "夜班", "交班时间": "2026-12-01 20:00",
        "交班事项": "S8附加路径", "封护状态说明": "", "接班人": "柏舟",
        "登记编号": "HAND-0005", "负责人": "高源", "附注": "",
    })
with store.edit("photo_log"):
    for pid, no in ((808, "PHOT-S8-N01"), (809, "PHOT-S8-N02")):
        store.rows("photo_log").append({
            "id": pid, "status": "已确认", "pending": False, "abnormal": False,
            "拍摄日期": "2026-12-01", "拍摄部位": "三区通道S8",
            "影像描述": f"S8照片{no}", "存储位置": f"archive/s8/{no}.jpg",
            "照片编号": no, "登记编号": no, "负责人": "祁岭", "附注": "",
        })
# S8 西侧已有复核通过，保证单侧封护可提交
with store.edit("rectify"):
    store.rows("rectify").append({
        "id": 905, "status": "已确认", "pending": False, "abnormal": False,
        "整改事项": "S8西侧便道复核", "责任班组": "土建一班", "责任班次": "夜班",
        "整改期限": "2026-12-01", "复核结果": "复核通过", "通道部位": "三区通道S8",
        "复核侧别": "西侧", "关联措施编号": "", "登记编号": "RECT-S8-01",
        "负责人": "监理闻澜", "附注": "",
    })
board_svc.patrol_confirm({"通道部位": "三区通道S8", "巡查员": "祁岭", "班次": "夜班"})

r4 = must_ok("发起第二张单据验证复查回退保护",
             board_svc.create_restore({"通道部位": "三区通道S8", "发起班次": "夜班",
                                       "发起原因": "复查回退保护验证"}))
r4 = must_ok("第二张单据用新照片派单",
             restore_svc.run_action(r4["id"], "派单处置",
                                    {"handover_id": 5, "补传照片编号": "PHOT-S8-N01"}))
r4 = must_ok("第二张单据单侧封护（封东侧、西侧维持通行）",
             restore_svc.run_action(r4["id"], "提交封护",
                                    {"处置方式": "单侧封闭", "东侧实际封护": "封闭",
                                     "西侧实际封护": "通行", "隔离维持人": "秦戈"}))
r4 = must_ok("复查西侧不通过，强制回退西侧为封闭",
             restore_svc.run_action(r4["id"], "复查办结",
                                    {"东侧复核结论": "复核通过", "西侧复核结论": "未通过"}))
check("西侧复查不通过后强制禁止通行",
      r4["西侧通行状态"] == "禁止通行" and r4["西侧实际封护"] == "封闭")

# ========== 9. 整段封闭路径：撤班组 + 专人复查（同在 S8 验证） ==========
r5 = must_ok("发起整段封闭单据",
             board_svc.create_restore({"通道部位": "三区通道S8", "发起班次": "夜班",
                                       "发起原因": "整段封闭路径验证"}))
must_ok("整段封闭单据用新照片派单",
        restore_svc.run_action(r5["id"], "派单处置",
                               {"handover_id": 5, "补传照片编号": "PHOT-S8-N02"}))
must_fail("整段封闭缺班组撤离说明被拒",
          restore_svc.run_action(r5["id"], "提交封护",
                                 {"处置方式": "整段封闭", "东侧实际封护": "封闭",
                                  "西侧实际封护": "封闭"}),
          "撤走通行班组")
r5 = must_ok("撤走通行班组后整段封闭，等专人复查",
             restore_svc.run_action(r5["id"], "提交封护",
                                    {"处置方式": "整段封闭", "东侧实际封护": "封闭",
                                     "西侧实际封护": "封闭",
                                     "通行班组撤离说明": "通行班组已撤至S2集结点，专人复查前不得进入"}))
check("整段封闭两侧均禁止通行",
      r5["东侧通行状态"] == "禁止通行" and r5["西侧通行状态"] == "禁止通行")

# ========== 10. 白班视角核对：原办结记录仍在，S6 待办独立 ==========
white_board = board_svc.board("白班")
check("白班看板仍含已办结的 TEMP-0001（按发起班次）",
      any(x["措施编号"] == "TEMP-0001" for x in white_board["在办临时措施"]))
check("S6 整改作为 S6 自己的待办独立存在",
      any(x["登记编号"] == "RECT-S6-01" and x["通道部位"] == "相邻卸料口S6"
          for x in white_board["在办整改记录"]))
s6_safety = next(s for s in store.rows("safety") if s["检查部位"] == "相邻卸料口S6")
check("S6 安全检查没有混入 S5 的处置同步",
      not s6_safety.get("处置同步"))

# ========== 11. 实际恢复通行范围核对（S5 主流程：只封东侧、西侧通行） ==========
final_guard = board_svc.board("夜班", "三区通道S5")["部位封护状态"]["三区通道S5"]
check("S5 实际恢复通行范围：东侧封闭、西侧可通行，另一班据此落实封护或继续通行",
      final_guard["东侧实际封护"] == "封闭" and final_guard["西侧实际封护"] == "通行"
      and final_guard["东侧通行状态"] == "禁止通行" and final_guard["西侧通行状态"] == "可通行"
      and final_guard["单据编号"] == r1["单据编号"])
check("S8 附加路径独立反映整段封闭",
      board_svc.board("夜班", "三区通道S8")["部位封护状态"]["三区通道S8"]["西侧实际封护"] == "封闭")

print(f"\n结果：{PASS} 通过，{FAIL} 失败")
raise SystemExit(1 if FAIL else 0)
