"""按任务描述的操作顺序做 HTTP 级全流程走查（对接已启动的 8000 服务）。"""
import json
import urllib.parse
import urllib.request

BASE = "http://127.0.0.1:8000/api"


def call(method, path, body=None):
    data = json.dumps(body, ensure_ascii=False).encode() if body is not None else None
    req = urllib.request.Request(BASE + path, data=data, method=method,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req) as resp:
        return json.load(resp)


def act(module, entry_id, action, **values):
    return call("POST", f"/{module}/{entry_id}/actions", {"action": action, "values": values})


def board(shift, site=None):
    qs = urllib.parse.urlencode({"shift": shift, **({"site": site} if site else {})})
    return call("GET", f"/shift-board?{qs}")


def step(title):
    print(f"\n===== {title} =====")


# 步骤1：白班原复核、撤围挡、已开放记录保留
step("1. 白班历史记录保留（只记便道，盖板下未纳入）")
for m in call("GET", "/temp_measure?size=10")["items"]:
    print(" 措施", m["措施编号"], m["发起班次"], m["status"], "|", m["核查结论"][:24])

# 步骤2：夜班补传照片归原次核查
step("2. 夜班补传照片归原次核查，S6 照片独立")
for p in call("GET", "/photo_log?size=10")["items"]:
    if p["拍摄部位"] in ("三区通道S5", "相邻卸料口S6"):
        print(" 影像", p["登记编号"], p["拍摄部位"])

# 步骤3：切到夜班看板，看待接和在办
step("3. 夜班看板：待接回执 + 在办事项")
nb = board("夜班", "三区通道S5")
print(" 待接:", [x["回执编号"] for x in nb["待接事项"]])
print(" 在办措施:", [(x["措施编号"], x["状态"]) for x in nb["在办临时措施"]])
print(" 在办整改:", [(x["登记编号"], x["状态"]) for x in nb["在办整改记录"]])

# 步骤4：接班接收，进入接班视图看东西侧通行状态
step("4. 接班接收 HAND-0002，进入接班视图")
r = act("handover", 2, "接班接收", 接班人="夜班值班长柏舟")
print(" ", r["ok"], r["entry"]["status"])
view = call("GET", "/shift-board/handovers/2")
print(" 接班视图东侧:", view["接班视图"]["东侧通行状态"])
print(" 接班视图西侧:", view["接班视图"]["西侧通行状态"])

# 步骤5：班组凭回执领取临时措施核查
step("5. 班组凭 HAND-0002 领取 TEMP-0002 核查")
r = act("temp_measure", 2, "领取核查", handover_id=2, 责任班组="土建一班")
print(" ", r["ok"], r["message"], "| 绑定回执:", r["entry"].get("领取回执编号"))

# 步骤6：整改记录凭回执领取本次临时措施复核
step("6. RECT-S5-02 凭回执领取 TEMP-0002 复核，并提交东侧实地复核")
r = act("rectify", 902, "领取复核", handover_id=2, 关联措施编号="TEMP-0002")
print(" ", r["ok"], r["message"])
r = act("rectify", 902, "确认整改", 复核侧别="东侧", 复核结果="复核通过",
        复查说明="盖板下空槽支模回填，东侧实地复核通过")
print(" ", r["ok"], r["message"], r["entry"]["status"])

# 步骤7：巡查确认 + 从看板发起恢复防护（不预选封侧）
step("7. 巡查确认可隔开；看板发起恢复防护（不预选封哪一侧）")
r = call("POST", "/shift-board/patrol", {"values": {"通道部位": "三区通道S5", "巡查员": "祁岭", "班次": "夜班"}})
print(" 巡查:", r["ok"], r["message"])
r = call("POST", "/shift-board/restores", {"values": {
    "通道部位": "三区通道S5", "发起班次": "夜班", "发起原因": "东侧盖板下空槽需恢复防护"}})
rid = r["entry"]["id"]
print(" 发起:", r["ok"], r["entry"]["单据编号"], "两侧封护为空:",
      r["entry"]["东侧实际封护"] == "" and r["entry"]["西侧实际封护"] == "")

# 步骤8：按新回执实际设防——派单（S6照片被拒、同照片去重）
step("8. 派单：S6 照片被拒、本部位照片成功")
r = act("guard_restore", rid, "派单处置", handover_id=2, 补传照片编号="PHOT-S6-D01")
print(" S6照片:", r["ok"], r["message"])
r = act("guard_restore", rid, "派单处置", handover_id=2, 补传照片编号="PHOT-S5-N01")
print(" S5照片:", r["ok"], r["message"], r["entry"]["status"])

# 步骤9：从整改提交东侧复核后，只封东侧保西侧通行
step("9. 只封东侧、西侧维持通行（含路口隔离维持人）")
r = act("guard_restore", rid, "提交封护", 处置方式="单侧封闭",
        东侧实际封护="封闭", 西侧实际封护="通行", 隔离维持人="路口值守员秦戈",
        封护说明="围挡复位封东侧空槽，西侧便道保留通行")
print(" ", r["ok"], r["message"])
print(" 东侧:", r["entry"]["东侧通行状态"], "| 西侧:", r["entry"]["西侧通行状态"])

# 步骤10：复查办结，分侧结论同步安全检查
step("10. 复查办结，分侧结论同步安全检查")
r = act("guard_restore", rid, "复查办结", 东侧复核结论="复核通过",
        西侧复核结论="复核通过", 复查人="专人复查组", 复查说明="东侧整改到位，西侧通行正常")
print(" ", r["ok"], r["entry"]["status"])

# 步骤11：重新进入看板核对实际恢复范围、白班原办结、S6 待办
step("11. 重新进入看板核对")
final = board("夜班", "三区通道S5")
g = final["部位封护状态"]["三区通道S5"]
print(" S5 实际封护 东/西:", g["东侧实际封护"], "/", g["西侧实际封护"],
      "| 通行:", g["东侧通行状态"], "/", g["西侧通行状态"])
wb = board("白班")
print(" 白班原办结措施:", [x["措施编号"] for x in wb["在办临时措施"]])
print(" S6 自己的待办:", [x["登记编号"] for x in wb["在办整改记录"] if x["通道部位"] == "相邻卸料口S6"])
s6 = next(s for s in call("GET", "/safety?size=100")["items"] if s["检查部位"] == "相邻卸料口S6")
print(" S6 安全检查无 S5 同步:", not s6.get("处置同步"))
s5 = next(s for s in call("GET", "/safety?size=100")["items"] if s["登记编号"] == "SAFE-S5-02")
print(" S5 安全检查同步留痕条数:", len(s5.get("处置同步", [])))
print("\n全流程走查完成。")
