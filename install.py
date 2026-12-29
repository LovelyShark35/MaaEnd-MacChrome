#!/usr/bin/env python3
"""Prepare the Chrome adaptation from the locally installed MaaEnd bundle."""
import json
import os
import platform
import sys
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from task_overrides import phase_three_pipeline, phase_two_options, phase_two_pipeline
from task_overrides import CREDIT_AGENT, credit_options, daily_pipeline, outpost_options, transaction_pipeline, zone_options

PROJECT = Path(__file__).resolve().parent


def locate(key, name):
    if os.environ.get(key):
        return Path(os.environ[key]).expanduser().resolve()
    paths = [Path("/Applications") / name, Path.home() / "Applications" / name]
    return next((p for p in paths if p.is_dir()), paths[0])


SOURCE = locate("MAAEND_APP", "MaaEnd.app")
CHROME = locate("CHROME_APP", "Google Chrome.app")
VERSION = "v3.5.0-beta.5"
DESTINATION = PROJECT / "MaaEnd Chrome Alpha.app"
CONTROLLER = "MacChrome"
LIBRARY = "libMaaEndChromeController.dylib"
PROFILE = str(Path.home() / "Library/Application Support/MaaEnd-MacChrome-Alpha/chrome-profile")
GROUPS = {"other_menu", "dijiang_ship", "regional_development", "open_world"}
PHASE_TWO = ("EnvironmentMonitoring", "ResourceRecycleStation", "AutoStockpile")
TASKS = (
    "DailyRewards", "Crafting", "GearAssembly", "DijiangRewards",
    "CreditShopping", "OutpostTrading", "VisitFriends", "ExclusionZoneRebuilding", *PHASE_TWO,
)
DAILY_TAB_SELECTED = {
    "method": 40,
    "lower": [24, 125, 190],
    "upper": [33, 255, 255],
    "count": 2300,
}


def read_jsonc(path):
    syntax = re.compile(r'"(?:[^"\\]|\\.)*"|//[^\n]*|/\*[\s\S]*?\*/')
    cleaned = syntax.sub(
        lambda match: match[0] if match[0].startswith('"') else " ", path.read_text()
    )
    return json.loads(cleaned)


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=4) + "\n")


def attach(base, name, adapt=None):
    """Hand an upstream task file over to the Chrome controller."""
    path = base / f"tasks/{name}.json"
    document = read_jsonc(path)
    for task in document["task"]:
        task["controller"] = [CONTROLLER]
    if adapt:
        adapt(document)
    write_json(path, document)


def configure_resources(base, node):
    manifest = read_jsonc(base / "interface.json")
    if manifest["version"] != VERSION:
        raise SystemExit("本安装器需要任务资源 v3.5.0-beta.5。")

    original_cloud = next(c for c in manifest["controller"] if c["name"] == "CloudWeb")
    manifest["name"] = "MaaEndMacChromeAlpha"
    manifest["controller"] = [{
        "name": CONTROLLER,
        "type": "Custom",
        "label": "Mac Chrome 云终末地",
        "attach_resource_path": [
            *original_cloud["attach_resource_path"], "./resource_mac_chrome"
        ],
        "custom": {
            "library": f"chrome-controller/{LIBRARY}",
            "config": {
                "node": node,
                "profile": PROFILE,
            },
        },
    }]
    for key in ("mirrorchyan_rid", "mirrorchyan_multiplatform", "github", "welcome", "telemetry"):
        manifest.pop(key, None)
    manifest["group"] = [
        group for group in manifest["group"] if group["name"] in GROUPS
    ]
    manifest["import"] = [f"tasks/{name}.json" for name in TASKS]
    python = sys.executable
    manifest["agent"].append({"child_exec": python, "child_args": ["-B", CREDIT_AGENT]})

    daily_path = base / "tasks/DailyRewards.json"
    daily = read_jsonc(daily_path)
    daily_task = daily["task"][0]
    daily_task["controller"] = [CONTROLLER]
    daily_task["option"] = [
        "DailyEmailRewards", "DailyTaskRewards", "DailyProtocolPassRewards",
        "DailyActivityFullWarning",
    ]
    for option in ("DailyClaimDeliveryJobsRewards", "DailyEventRewards",
                   "DailyExclusionZoneRebuildingRewards"):
        daily["option"].pop(option)
    for option in ("DailyEmailRewards", "DailyTaskRewards", "DailyProtocolPassRewards"):
        daily["option"][option]["default_case"] = "No"
    max_crafting = "MacChromeCraftMaximum"
    click_max = "CraftingTaskClickMax"
    daily["option"]["DailyTaskCreation"]["cases"][0]["option"].append(max_crafting)
    daily["option"][max_crafting] = {
        "type": "switch",
        "label": "按最大份数制作",
        "description": "开启后每轮会尽可能制作更多份数，消耗更多材料。",
        "default_case": "No",
        "cases": [
            {"name": name, "pipeline_override": {click_max: {"enabled": enabled}}}
            for name, enabled in (("Yes", True), ("No", False))
        ],
    }
    write_json(daily_path, daily)

    for name in ("Crafting", "GearAssembly"):
        path = base / f"tasks/{name}.json"
        write_json(path, {"option": read_jsonc(path)["option"]})

    # Upstream DijiangRewards is imported as-is. The earlier hand-trimmed two-option
    # rewrite dropped StageTaskSetting/ClueSetting/SelectToGrow, and CreditShopping
    # reuses the reception-room clue nodes that only exist in the full version.
    attach(base, "DijiangRewards")
    policy = read_jsonc(PROJECT / "credit.json")
    validate_policy(policy)
    attach(base, "CreditShopping", lambda doc: credit_options(doc, policy))
    attach(base, "OutpostTrading", outpost_options)
    attach(base, "VisitFriends")
    attach(base, "ExclusionZoneRebuilding", zone_options)

    for name in PHASE_TWO:
        attach(base, name, phase_two_options)

    overlay = base / "resource_mac_chrome/pipeline"
    overlay.mkdir(parents=True)
    original = read_jsonc(base / "resource/pipeline/nodes.json")
    write_json(overlay / "MacChrome.json", {
        **daily_pipeline(original, DAILY_TAB_SELECTED),
        **transaction_pipeline(original),
        **phase_two_pipeline(original),
        **phase_three_pipeline(original),
    })
    write_json(base / "interface.json", manifest)
    (base / CREDIT_AGENT).parent.mkdir(exist_ok=True)
    shutil.copy2(PROJECT / "mac_chrome_tasks.py", base / CREDIT_AGENT)
    shutil.copy2(PROJECT / "task_overrides.py", (base / CREDIT_AGENT).parent)
    write_json((base / CREDIT_AGENT).with_name("credit.json"), policy)


def configure(bundle, node):
    base = bundle / "Contents/MacOS"
    configure_resources(base, node)
    target = base / "chrome-controller"
    target.mkdir()
    for name in (LIBRARY, "chrome-bridge.mjs"):
        shutil.copy2(PROJECT / "controller" / name, target / name)

    plist = bundle / "Contents/Info.plist"
    for key, value in (
        ("CFBundleIdentifier", "io.github.lovelyshark35.maaendchrome.alpha"), ("CFBundleName", "MaaEnd Chrome Alpha")
    ):
        subprocess.run(["/usr/libexec/PlistBuddy", "-c", f"Set :{key} {value}", plist],
                       check=True)
    for attribute in ("com.apple.ResourceFork", "com.apple.FinderInfo"):
        subprocess.run(["/usr/bin/xattr", "-rd", attribute, bundle], check=False,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    subprocess.run(["/usr/bin/codesign", "--deep", "--force", "--sign", "-", bundle], check=True)
    subprocess.run(["/usr/bin/codesign", "--verify", "--strict", bundle], check=True)


def validate_policy(policy):
    if (not isinstance(policy, dict) or set(policy) != {"allow_refresh", "refresh_above", "stop_below"}
            or type(policy["allow_refresh"]) is not bool
            or any(type(policy[k]) is not int for k in ("refresh_above", "stop_below"))
            or not 1 <= policy["stop_below"] <= policy["refresh_above"]
            or policy["refresh_above"] < 80):
        raise SystemExit("credit.json 配置有误，请按 README 检查。")


def check():
    if platform.system() != "Darwin" or platform.machine() != "arm64":
        raise SystemExit("仅支持 Apple Silicon Mac，请使用原生 arm64 终端和 Python。")
    if sys.version_info < (3, 9):
        raise SystemExit("请安装 Python 3.9 或更新版本。")
    if not (CHROME / "Contents/MacOS/Google Chrome").is_file():
        raise SystemExit("未检测到 Google Chrome，请安装或指定 CHROME_APP。")
    base = SOURCE / "Contents/MacOS"
    if not (base / "interface.json").is_file():
        raise SystemExit("未检测到 MaaEnd.app，请安装或指定 MAAEND_APP。")
    if read_jsonc(base / "interface.json").get("version") != VERSION:
        raise SystemExit("请使用 MaaEnd " + VERSION + "，其他版本的任务结构尚未核对。")
    if (base / "chrome-controller").exists():
        raise SystemExit("请选择未修改的上游 MaaEnd.app。")
    node = shutil.which("node")
    if not node or subprocess.run([node, "-e", "process.exit(typeof WebSocket==='function' && parseInt(process.versions.node)>=22 ? 0:1)"]).returncode:
        raise SystemExit("请安装支持 WebSocket 的 Node.js 22.4 或更新版本。")
    if subprocess.run(["/usr/bin/xcode-select", "-p"], stdout=subprocess.DEVNULL).returncode:
        raise SystemExit("请先运行 xcode-select --install。")
    validate_policy(read_jsonc(PROJECT / "credit.json"))
    print("环境检查通过，MaaEnd " + VERSION + "，Apple Silicon，Chrome、Python、Node 和编译工具可用。")
    return str(Path(node).absolute())


def main():
    node = check()
    if sys.argv[1:] == ["--check"]:
        print("已生成适配版" if DESTINATION.is_dir() else "尚未生成适配版")
        print("存在专用 Chrome 端口文件（不代表已连接）" if (Path(PROFILE) / "DevToolsActivePort").is_file()
              else "未检测到专用 Chrome 端口文件")
        return
    if sys.argv[1:]:
        raise SystemExit("仅支持 --check 参数。")
    if DESTINATION.exists() or DESTINATION.is_symlink():
        raise SystemExit("目标应用已存在。请先退出并移走本目录中的旧 Alpha 应用。")
    subprocess.run(["/bin/sh", PROJECT / "controller/build.sh"], check=True)
    with tempfile.TemporaryDirectory(prefix="maaend-chrome-", dir="/private/tmp") as directory:
        staging = Path(directory) / DESTINATION.name
        subprocess.run(["/usr/bin/ditto", SOURCE, staging], check=True)
        configure(staging, node)
        shutil.move(staging, DESTINATION)
    subprocess.run(["/usr/bin/codesign", "--verify", DESTINATION], check=True)
    print("已生成 MaaEnd Chrome Alpha.app。请阅读风险说明。")


if __name__ == "__main__":
    main()
