"""Mac Chrome task options and pipeline overrides for the beta.5 resources."""
from copy import deepcopy

CREDIT_ITEMS_NODE = "MacChromeCreditSelectedItems"
CREDIT_AGENT = "agent/mac-chrome-tasks.py"
DAILY_WORK = [
    "DailyTaskUpgradeWeapon", "DailyTaskCreation",
    "DailyTaskAssemble", "DailyTaskLevelUpOperator",
]
TRADE_LINE = [1020, 485, 201, 79]
OUTPOST_NAMES = ("RefugeeCamp", "InfraStation", "ReconstructionHQ",
                 "SkyKingFlatsConstructionSite", "CardiacRemediationStation",
                 "XiranflowCloudseederStation")
TRADE_STOCK = [1080, 308, 111, 30]
TELEPORT_LABEL_ROI = [1120, 630, 120, 70]


def credit_options(document, policy):
    task = document["task"][0]
    selection = deepcopy(document["option"]["CreditShoppingPriority2Items"])
    selection["label"] = "非折扣补购商品（折扣商品全部参与）"
    selection["default_case"] = []
    for case in selection["cases"]:
        override = case["pipeline_override"]["CreditShoppingPriority2Item"]
        case["pipeline_override"] = {CREDIT_ITEMS_NODE: override}
    selection["cases"] = [case for case in selection["cases"]
                          if case["name"] not in {"ArsenalTicket", "Oroberyl"}]
    task["option"] = ["CreditShoppingPriority2Items"]
    refresh = (f"折扣清空且余额大于 {policy['refresh_above']} 时花 80 刷新，每轮最多一次。"
               if policy['allow_refresh'] else "已关闭付费刷新。")
    task["description"] = (f"优先购买嵌晶玉与武库配额。余额达到 {policy['stop_below']} 时优先购买折扣商品。"
                           + refresh + "其余按实付价格补购所选商品。")
    task.pop("pipeline_override", None)
    document["option"] = {"CreditShoppingPriority2Items": selection}


def outpost_options(document):
    task = document["task"][0]
    task["option"] = ["SellProductSchedule", "ValleyIVSell", "WulingSell"]
    task["description"] = "沿用各据点当前商品，滑至最大份数后交易一次。"
    keep = {
        "SellProductSchedule", "ValleyIVSell", "WulingSell",
        "ValleyIVRefugeeCamp", "ValleyIVInfraStation", "ValleyIVReconstructionHQ",
        "WulingSkyKingFlatsConstructionSite", "WulingCardiacRemediationStation",
        "WulingXiranflowCloudseederStation",
    }
    document["option"] = {key: value for key, value in document["option"].items() if key in keep}
    for region in ("ValleyIVSell", "WulingSell"):
        for case in document["option"][region]["cases"]:
            if "option" in case:
                case["option"] = [name for name in case["option"] if name in keep]


def daily_pipeline(original, tab_selected):
    enter_daily = {
        "action": "Custom",
        "custom_action": "SubTask",
        "custom_action_param": {"sub": ["SceneEnterMenuOperationalManualDaily"]},
    }
    settle = {"post_delay": 400, "post_wait_freezes": {
        "target": [350, 210, 740, 350], "time": 300, "timeout": 1600,
    }}
    top = {"action": "Swipe", "begin": [630, 232], "end": [630, 556], **settle}
    down = {**original["DailyTaskScrollDown"], **settle, "max_hit": 5}
    work_next = [
        *DAILY_WORK, "DailyTaskScrollFinished", "[JumpBack]MacChromeDailyWorkScroll",
    ]
    claim_next = [
        "[JumpBack]DailyTaskClaimSingleReward", "[JumpBack]DailyTaskClaimActivityRewards",
        "MacChromeDailyClaimFinished", "[JumpBack]DailyTaskScrollDown",
        "DailyTaskActivityFullCheck", "DailyTaskComplete",
    ]
    overlay = {
        "DailyRewardStart": {"next": [
            "[JumpBack]DailyTaskRewardSub",
            "[JumpBack]DailyEmailRewardSub",
            "[JumpBack]DailyProtocolPassRewardSub",
            "MacChromeDailyExit",
        ]},
        "__ScenePrivateMenuOperationalManualDailyTabSelected": tab_selected,
        "DailyTaskRewardSub": {
            "focus": {"Node.Recognition.Succeeded": "检查已勾选且可前往的每日任务"},
            "next": ["MacChromeDailyWorkThenClaim"],
        },
        "MacChromeDailyWorkThenClaim": {
            "action": "Custom", "custom_action": "SubTask",
            "custom_action_param": {"sub": ["MacChromeDailyWorkStart"]},
            "next": ["DailyTaskStart"],
        },
        "MacChromeDailyWorkStart": {**enter_daily, "next": ["MacChromeDailyWorkReset"]},
        "MacChromeDailyWorkReset": {**top, "next": ["MacChromeDailyWorkTop"]},
        "MacChromeDailyWorkTop": {**top, "next": work_next + ["DailyTaskComplete"]},
        "MacChromeDailyWorkScroll": {**down, "max_hit": 12},
        "DailyTaskScrollDown": down,
        "DailyTaskStart": {
            "focus": {"Node.Recognition.Succeeded": "开始领取每日任务和活跃度奖励"},
            "next": ["MacChromeDailyClaimReset"],
        },
        "MacChromeDailyClaimReset": {**top, "next": ["MacChromeDailyClaimTop"]},
        "DailyTaskClaimActivityRewards": {
            **recognition("And", all_of=[
                "__ScenePrivateAnyEnterMenuOperationalManualDailySuccess",
                recognition("ColorMatch", roi=[205, 220, 30, 285], method=40,
                            lower=[6, 145, 180], upper=[21, 255, 255], connected=True, count=20),
            ], box_index=1),
            "max_hit": 5,
        },
        "MacChromeDailyClaimTop": {**top, "next": claim_next},
        "MacChromeDailyClaimFinished": {
            **original["DailyTaskScrollFinished"],
            "next": ["DailyTaskActivityFullCheck", "DailyTaskComplete"],
        },
        "CraftingTaskClickMax": {"enabled": False},
    }
    # One frame for both fields. A label at the edge of a moving list must
    # never consume the one allowed attempt until its own Go button is visible.
    labels = ["武器升级", "简易制作", "装备制造", "干员升级"]
    for name, label in zip(DAILY_WORK, labels):
        row = "MacChrome" + name + "Row"
        overlay[row] = {"recognition": original[name]["recognition"]}
        go = recognition("OCR", roi=row, roi_offset=[560, -18, -5, 32],
                         expected=["^前往$", "^Go$"])
        upstream = original[name + "IsValid"]
        overlay[name] = {
            **recognition("And", all_of=[row, go], box_index=1),
            "action": upstream["action"], "custom_action": upstream["custom_action"],
            "custom_action_param": upstream["custom_action_param"],
            "focus": {"Node.Recognition.Succeeded": "开始执行每日任务 · " + label},
            "max_hit": 1, "next": ["MacChromeDailyWorkStart"],
        }
    return overlay


def recognition(kind, **params):
    return {"recognition": {"type": kind, "param": params}}


def zone_options(document):
    task = document["task"][0]
    task.update(label="重建禁区维护奖励", entry="MacChromeZoneStart",
                description="进入武陵重建禁区，仅领取持续维护奖励。未解锁、建设中或暂无奖励时跳过。")


def zone_pipeline(original):
    # Use a separate subtask so the common exit runs after all successful paths,
    # including the upstream reward popup confirmation.
    zone = "ExclusionZoneRebuilding"
    scene = "SceneEnterMenuRegionalDevelopmentWuling" + zone
    private = "__ScenePrivateMenuRegionalDevelopmentWuling"
    locked = original[private + zone + "Locked"]
    return {
        "MacChromeZoneStart": {
            "action": "Custom", "custom_action": "SubTask",
            "custom_action_param": {"sub": [zone + "Entry"]},
            "next": ["SceneAnyEnterWorld"],
        },
        zone + "Entry": {
            "post_delay": 850,
            "next": [zone + "InScene", "[JumpBack]MacChromeDismissGoods", "MacChromeZoneNavigate"],
        },
        "MacChromeDismissGoods": {
            **original["OutpostTradingCloseGoodsAfterExhausted"],
            "next": [], "post_delay": 950, "max_hit": 2,
            "desc": "确认货品选择弹窗后只关闭，不更换货品",
        },
        "__ScenePrivateMenuRegionalDevelopmentView2EnterMenuRegionalDevelopment": {
            "post_delay": 950,
            "next": ["__ScenePrivateAnyEnterMenuRegionalDevelopmentSuccess",
                     "[JumpBack]MacChromeDismissGoods", "MacChromeLeaveOutpostAgain"],
        },
        "MacChromeLeaveOutpostAgain": {
            **recognition("And", all_of=["OutpostTradingInOutpost", "CloseButtonType1"], box_index=1),
            "action": "Click", "post_delay": 950, "max_hit": 1,
            "next": ["__ScenePrivateAnyEnterMenuRegionalDevelopmentSuccess"],
        },
        "MacChromeZoneNavigate": {
            **original[scene], "next": ["MacChromeZoneLocked", "MacChromeZoneOpen"],
        },
        "MacChromeZoneLocked": {
            **recognition("And", all_of=locked["all_of"]),
            "focus": {"Node.Recognition.Succeeded": "重建禁区未解锁，跳过"},
        },
        "MacChromeZoneOpen": {
            **original[private + "Enter" + zone], "next": [zone + "InScene"],
            "post_delay": 500,
        },
        zone + "InScene": {
            "next": [zone + "ConstructionStage", zone + "Empty", zone + "Claim"],
            "pre_wait_freezes": 250, "timeout": 9000,
        },
        zone + "ConstructionStage": {
            "focus": {"Node.Recognition.Succeeded": "重建禁区仍在建设中，跳过"},
        },
        # The disabled button moved up. Confirm maintenance plus either the
        # disabled label or an explicit zero in the pending-rewards row.
        zone + "UnavailableButton": {"roi": [1125, 215, 129, 50]},
        zone + "Empty": {
            **recognition("And", all_of=[
                zone + "Page",
                recognition("Or", any_of=[
                    zone + "UnavailableButton",
                    recognition("OCR", roi=[900, 188, 224, 35],
                                expected=[r"待领取的维护奖励\s*0\s*[/／]\s*3$"]),
                ]),
            ]),
            "focus": {"Node.Recognition.Succeeded": "重建禁区暂无维护奖励"},
        },
        zone + "Claim": {
            **recognition("And", all_of=["InRegionalDevelopmentWuling" + zone,
                          zone + "Page", zone + "ClaimButton"], box_index=2),
            "max_hit": 1,
            "focus": {"Node.Recognition.Succeeded": "发现持续维护奖励，尝试领取"},
        },
    }


def dijiang_reward_pipeline(original):
    # A second reward can appear after the first click. Keep each collection's
    # retry budget independent and never repeat AddItemData or the collection.
    ready = "MacChromeDijiangNexusReady"
    clicks = [f"MacChromeDijiangRewardClose{i}" for i in range(4)]
    nodes = {
        "DijiangRewardsFastCollectAddItemData": {"next": [clicks[0], ready]},
        ready: recognition("And", all_of=["InControlNexus"]),
    }
    for i, name in enumerate(clicks):
        nodes[name] = {
            **original["SceneNoticeRewardsConfirmClick"],
            "action": {"type": "Click", "param": {"target_offset": [10, 10, -20, -20]}},
            "post_delay": 650,
            "timeout": 6000,
            "next": ["[JumpBack]SceneNoticeRewardsUpgrade", *clicks[i+1:i+2], ready],
        }
        if i:
            nodes[name]["focus"] = {
                "Node.Recognition.Succeeded": f"帝江号奖励仍在显示，重新确认（{i}/3）"
            }
    nodes[clicks[-1]]["focus"]["Node.PipelineNode.Failed"] = "帝江号领奖后未返回总控中枢"
    return nodes


def navigation_pipeline(original):
    # Keep original detectors as alternatives, and use two independent landmarks
    # where Chrome's scaling, floating icon or stream compression hides a template.
    close = "MacChromeCloseKnownPanel"
    # Factory overview still shows the world HUD. Recover before evaluating
    # world/menu shortcuts, including when the task starts on this screen.
    exit_top = "[JumpBack]MacChromeExitTopView"
    menu_guards = {
        name: {"next": [exit_top, *node["next"]]}
        for name, node in original.items()
        if name.startswith("SceneEnterMenu") and any(
            "WorldEnterMenu" in child for child in node.get("next", []))
    }
    world = [exit_top, "[JumpBack]MacChromeMapClose", "[JumpBack]MacChromeGrowBack", "[JumpBack]MacChromeCabinClose", *original["SceneAnyEnterWorld"]["next"]]
    world.insert(world.index("[JumpBack]__ScenePrivateAnyExit"), "[JumpBack]" + close)
    enter = "__ScenePrivateMapAnyEnterWorldDijiang"
    pick = "__ScenePrivateMapDijiangEnterTeleport"
    pass_success = "__ScenePrivateAnyEnterMenuProtocolPassSuccess"
    pass_match = recognition("Or", any_of=[
        {"recognition": original["InProtocolPass"]["recognition"]},
        recognition("And", all_of=["DailyProtocolRewardsEnter", "DailyProtocolMissionsEnter"]),
    ])
    return {
        **menu_guards,
        # The view can settle into overhead mode after InWorld succeeds.
        "__ScenePrivateWorldEnterMenuShop": {
            "next": [exit_top, *original["__ScenePrivateWorldEnterMenuShop"]["next"]],
        },
        "MacChromeTopViewLabel": recognition("OCR", roi=[521, 39, 115, 44],
                                             expected=["^退出俯瞰$"], threshold=0.8),
        "MacChromeExitTopView": {
            **recognition("And", all_of=[
                "MacChromeTopViewLabel",
                recognition("OCR", roi=[626, 35, 138, 51], expected=["(?i)CAPS\\s*LOCK"]),
            ]),
            "action": "ClickKey", "key": 20, "post_delay": 1100,
            "next": ["MacChromeTopViewCleared"], "max_hit": 2,
            "focus": {"Node.Recognition.Succeeded": "检测到工厂俯瞰模式，退出后继续"},
        },
        "MacChromeTopViewCleared": {
            **recognition("And", all_of=["MacChromeTopViewLabel"]),
            "inverse": True, "timeout": 6000, "post_delay": 350,
        },
        "InProtocolPass": pass_match,
        pass_success: pass_match,
        # In Chrome the switch icon starts at y=182. The upstream crop starts
        # at 190 and extends into the overview button below the region name.
        "__ChangeRegionButton": {"roi": [25, 150, 74, 90]},
        "__ChangeRegionButtonHover": {"roi": [25, 150, 74, 90]},
        "__ScenePrivateMenuRegionalDevelopmentAnyEnterMenuRegionalDevelopmentRegionChange": {
            **recognition("And", all_of=["InRegionalDevelopment", "ChangeRegionButton"],
                          box_index=1),
        },
        "MacChromeRegionalStandard": original["InRegionalDevelopment"],
        "InRegionalDevelopment": recognition("Or", any_of=[
            "MacChromeRegionalStandard",
            recognition("And", all_of=[
                "CheckRegionalDevelopmentText",
                recognition("OCR", roi=[741, 146, 195, 69], expected=["^据点管理$"]),
                recognition("OCR", roi=[742, 294, 189, 67], expected=["物资调度"]),
            ]),
        ]),
        "OutpostTradingCheckOutpostManagementText": {"roi": [741, 146, 240, 70]},
        "SceneAnyEnterWorld": {"next": world, "timeout": 10000},
        # max_hit is shared across a whole task. Reset only after a confirmed
        # world return, never on a failed retry or a JumpBack to the same panel.
        "__ScenePrivateAnyEnterWorldSuccess": {
            "action": "Custom", "custom_action": "ClearHitCount",
            "custom_action_param": {"nodes": [
                close, "__ScenePrivateAnyExit", "MacChromeMapClose", "MacChromeGrowBack", "MacChromeCabinClose",
            ], "strict": False},
        },
        close: {
            **recognition("And", all_of=[
                recognition("Or", any_of=["InControlNexus", "InProtocolPass",
                    "InOperationalManual", "DailyEmailAlreadyInEmail",
                    "InRegionalDevelopment", "InRegionalDevelopmentWulingExclusionZoneRebuilding",
                    "CreditShoppingScanItemTabSelected"]),
                "CloseButtonType1",
            ], box_index=1),
            "action": "Click", "post_delay": 850, "max_hit": 3,
        },
        **dijiang_reward_pipeline(original),
        "FinishDijiangRewards": {"next": ["SceneAnyEnterWorld"]},
        "MacChromeDailyExit": {
            "action": "Custom", "custom_action": "SubTask",
            "custom_action_param": {"sub": ["SceneAnyEnterWorld"]},
            "next": ["DailyRewardEnd"],
        },
        # The unselected icon scored 0.69791 on the 12/12 stream. Limit the
        # alternative to the central map strip, after matching the ship name.
        enter: {"next": ["MacChromeDijiangTeleportConfirm", *original[enter]["next"]]},
        "__ScenePrivateMapAnyEnterMapDijiang": {"max_hit": 8},
        pick: {
            "next": [*original[pick]["next"], "MacChromeDijiangTeleportConfirm"],
            **recognition("And", all_of=["InMapDijiang",
                recognition("TemplateMatch", roi=[280, 295, 640, 130],
                            template=["SceneManager/MapTeleport.png"], threshold=0.65),
            ], box_index=1),
            "post_delay": 450,
        },
        "MacChromeDijiangTeleportConfirm": {
            **original["__ScenePrivateMapTeleportConfirm"],
            **recognition("And", all_of=["__TeleportMapAny",
                recognition("OCR", roi=[947, 35, 257, 72], expected=["帝江号"]),
                "MacChromeTeleportLabel"], box_index=2),
        },
        "MacChromeTeleportLabel": {
            "recognition": "OCR", "roi": TELEPORT_LABEL_ROI, "expected": ["^传送$"],
        },
    }


def outpost_titles(original):
    # The old top edge at y=167 cut off the first stroke of 天. Read the
    # complete heading, keeping the separate upstream trade-screen check.
    titles = {"OutpostTradingCheck" + name + "Text": {"roi": [190, 145, 450, 65]}
              for name in OUTPOST_NAMES}
    sky = "OutpostTradingCheckSkyKingFlatsConstructionSiteText"
    titles[sky] = recognition("And", all_of=[
        recognition("OCR", roi=[190, 145, 450, 65],
                    expected=[*original[sky]["expected"], "^大王坪援建点$"]),
        recognition("OCR", roi=[132, 51, 204, 72], expected=["天王坪援建点"]),
        recognition("ColorMatch", roi=[144, 61, 180, 54], method=40,
                    lower=[23, 110, 170], upper=[35, 255, 255],
                    count=2400, connected=True),
    ])
    return titles


def trade_drags():
    # Each retry re-locates the handle. Never retry the trade submission itself.
    names = ["MacChromeOutpostSlide", "MacChromeOutpostRetry1", "MacChromeOutpostRetry2"]
    actions = {}
    for i, name in enumerate(names):
        actions[name] = {
            **recognition("And", all_of=["OutpostTradingInOutpost", "MacChromeTradeHandle"],
                          box_index=1),
            "action": {"type": "Swipe", "param": {
                "begin": True, "begin_offset": [12, 12, -24, -24],
                "end": [1192, 555, 5, 5], "duration": 550 + i * 150, "end_hold": 250}},
            "post_delay": 650, "timeout": 5500,
            "next": ["OutpostTradingSubmitTrade", *names[i+1:i+2]],
        }
    return actions


def transaction_pipeline(original):
    return {
        **navigation_pipeline(original),
        **zone_pipeline(original),
        **outpost_titles(original),
        "OutpostTradingWulingInitializePrioritySession": {
            "action": "DoNothing", "next": ["OutpostTradingWulingPrepareOperatorCache"],
        },
        "OutpostTradingValleyIVInitializePrioritySession": {
            "action": "DoNothing", "next": ["OutpostTradingValleyIVPrepareOperatorCache"],
        },
        "OutpostTradingWulingPrepareOperatorCache": {"action": "DoNothing"},
        "OutpostTradingValleyIVPrepareOperatorCache": {"action": "DoNothing"},
        "OutpostTradingReportLocationPlan": {"action": "DoNothing"},
        "OutpostTradingSellStart": {"action": "DoNothing", "next": [
            "OutpostTradingInsufficientStockBills", "MacChromeOutpostNoGoods",
            "MacChromeOutpostZeroStock", "MacChromeOutpostAlreadyMax", "MacChromeOutpostSlide",
        ]},
        "MacChromeOutpostNoGoods": {
            "recognition": "And", "all_of": ["OutpostTradingSelectGoodsToTrade"],
            "focus": {"Node.Recognition.Succeeded": "当前据点未选交易商品，已跳过"},
        },
        "MacChromeOutpostZeroStock": {
            "recognition": "OCR", "roi": TRADE_STOCK, "only_rec": True, "expected": ["^0$"],
            "focus": {"Node.Recognition.Succeeded": "当前商品库存为零，已跳过"},
        },
        "MacChromeOutpostAlreadyMax": {
            "recognition": "Custom", "custom_recognition": "MacChromeTradeAtMaximum",
            "next": ["OutpostTradingSubmitTrade"],
        },
        "MacChromeTradeHandle": recognition(
            "TemplateMatch", template=["BetterSliding/SwipeButton.png"],
            green_mask=True, roi=[1000, 508, 205, 92]),
        **trade_drags(),
        "OutpostTradingSubmitTrade": {
            "recognition": {"type": "And", "param": {"all_of": [
                "OutpostTradingInOutpost", "MacChromeOutpostAlreadyMax",
                {"recognition": {"type": "OCR", "param": {
                    "roi": [975, 615, 300, 105], "expected": ["^交易$"],
                }}},
            ], "box_index": 2}},
            "action": "Click", "focus": {"Node.PipelineNode.Failed": "请检查本次交易是否已成交"},
        },
        "OutpostTradingCloseTradeResult": {"next": []},
        # The selection checkbox attaches item IDs to this node.
        CREDIT_ITEMS_NODE: {"recognition": "DirectHit"},
        "CreditShoppingScanItem": {"next": ["MacChromeCreditBuy"]},
        "MacChromeCreditBuy": {
            "action": "Custom", "custom_action": "MacChromeCreditBuy",
            "focus": {"Node.PipelineNode.Failed": "信用点购物停止，请检查弹窗及当前余额"},
        },
    }


def phase_two_options(document):
    task = document["task"][0]
    name = task["name"]
    if name == "EnvironmentMonitoring":
        task.update(label="环境监测（实验）", entry="MacChromeMonitorStart",
                    description="检查武陵城郊和首墩终端。部分委托会自动传送、移动和拍照，偏航时请停止。")
    elif name == "ResourceRecycleStation":
        task.update(label="资源回收站", description="按选区从地图事务提醒远程收取资源。")
    elif name == "AutoStockpile":
        task.update(label="自动囤货", description="按原版策略实际购买所选地区的弹性需求物资，会消耗地区调度券。")
        for key in ("AutoStockpileAllowDataUpload", "AutoStockpileMinBuy"):
            document["option"][key]["default_case"] = "No"
        for region in ("ValleyIV", "Wuling"):
            key = "AutoStockpileElastic" + region
            off = next(c for c in document["option"][key]["cases"] if c["name"] == "No")
            off["pipeline_override"] = {key: {"enabled": False}}


def phase_two_pipeline(original):
    private = "__ScenePrivateMenuRegionalDevelopment"
    locked = original[private + "EnvironmentMonitoringLocked"]
    regions = {}
    for region, destination in (("Wuling", "QingboStockade"), ("ValleyIV", "ValleyPass")):
        # Some switches land directly on the destination without a dialog.
        # Match its region title and the regional UI before completing the switch.
        select = private + "SelectRegion" + region
        regions[select] = {
            "next": [*original[select]["next"],
                     "__ScenePrivateAnyEnterMenuRegionalDevelopment" + region + "Success"],
            "post_delay": 400,
        }
        button = private + region + "EnterTargetStockRedistribution"
        regions[button] = recognition("And", all_of=[
            recognition("Or", any_of=[
                recognition("OCR", roi=[742, 294, 189, 67], expected=["物资调度"], threshold=0.8),
                original[button]["all_of"][0],
            ]),
            "InRegionalDevelopment" + region,
        ])
        # The reminder is shared across maps. Finish the region change first.
        regions["ResourceRecycleStation" + region + "Start"] = {
            "action": "Custom", "custom_action": "SubTask",
            "custom_action_param": {"sub": ["SceneEnterMap" + region + destination]},
            "next": ["ResourceRecycleClickReminder" + region], "post_delay": 450,
        }

    return {
        **regions,
        "MacChromeMonitorStart": {
            "action": "Custom", "custom_action": "SubTask",
            "custom_action_param": {"sub": ["MacChromeMonitorEntry"]},
            "next": ["SceneAnyEnterWorld"],
        },
        "MacChromeMonitorEntry": {"next": ["MacChromeMonitorReady", "MacChromeMonitorNavigate"]},
        "MacChromeMonitorReady": {
            **recognition("And", all_of=["EnvironmentMonitoringCheckOutskirtsMonitoringTerminalText"]),
            "next": ["EnvironmentMonitoringMain"],
        },
        "MacChromeMonitorNavigate": {
            "action": "Custom", "custom_action": "SubTask",
            "custom_action_param": {"sub": ["SceneEnterMenuRegionalDevelopmentWuling"]},
            "next": ["MacChromeMonitorLocked", "MacChromeMonitorOpen"],
        },
        "MacChromeMonitorLocked": {
            **recognition("And", all_of=["InRegionalDevelopmentWuling", *locked["all_of"]]),
            "focus": {"Node.Recognition.Succeeded": "环境监测未解锁，跳过"},
        },
        "MacChromeMonitorOpen": {
            **original[private + "WulingEnterTargetEnvironmentMonitoring"],
            "next": ["MacChromeMonitorReady"], "post_delay": 500,
        },
        "AutoStockpileDone": {"next": ["SceneAnyEnterWorld"]},
    }


def phase_three_pipeline(original):
    def text(region, *words):
        return recognition("OCR", roi=region, expected=list(words))

    def close(*guards):
        return {**recognition("And", all_of=[*guards, "CloseButtonType1"], box_index=len(guards)),
                "action": {"type": "Click", "param": {"target_offset": [10, 10, -20, -20]}},
                "post_delay": 950, "max_hit": 3}

    # The two dialogs share identical chrome. Route only by a matched message,
    # and click the text inside the yellow button, not the circular icon.
    def confirm(region, message):
        return recognition("And", all_of=[
            text(region, message), text([510, 430, 88, 58], "取消"), "YellowButtonBackground",
            text([730, 432, 93, 51], "^确认$"),
        ], box_index=3)

    picker = recognition("And", all_of=[
        text([28, 0, 230, 54], "选择培养对象"), "GrowthChamberInSelectTarget1",
        "GrowthChamberBackButton",
    ], box_index=2)
    back = {**picker, "action": "Click", "post_delay": 850, "max_hit": 2}
    search = list(original["GrowthChamberGrowViewIn"]["next"])
    search.append("MacChromeGrowMissing")

    # Skip blind Escape on a map, even when the cloud widget obscures the title.
    nodes = {
        "__ScenePrivateAnyExit": {"max_hit": 3, "post_delay": 1000},
        # Station details replace both the overview link and map HUD.
        "MacChromeMapClose": close(recognition("Or", any_of=[
            recognition("And", all_of=["InMapAny", text([1010, 619, 266, 100], "地区总览")]),
            recognition("And", all_of=[
                text([918, 26, 340, 106], r"资源回收站\s*[#＃]?\s*\d+"),
                text([940, 535, 336, 128], "回收站资源已收取", "正在回收"),
            ]),
        ])),
        # The sidebar is already visible during the tab transition. Wait for
        # layout, then retry only on the unselected market icon. No purchase
        # path until the upstream selected-icon check passes.
        "AutoStockpileGotoElasticGoods": {"post_delay": 900},
        "AutoStockpileSelectMarket": {
            "post_delay": 950,
            "next": ["AutoStockpileEnaureElasticClicked", "[JumpBack]MacChromeMarketRetry",
                     "[JumpBack]MacChromeMarketScroll"],
        },
        "MacChromeMarketRetry": {
            **original["AutoStockpileSelectMarket"],
            "action": {"type": "Click", "param": {"target_offset": [7, 4, -16, -17]}},
            "max_hit": 2, "next": [], "post_delay": 1100,
        },
        "MacChromeMarketScroll": {
            **recognition("And", all_of=[
                "AutoStockpileElasticGoodsSelected", "AutoStockpileFindMarketSidebar",
                "AutoStockpileFindMarketMark", text([50, 574, 250, 85], "^市场$"),
            ]),
            "action": {"type": "Swipe", "param": {
                "begin": [421, 618, 6, 6], "end": [421, 181, 6, 6],
                "duration": 580, "end_hold": 180}},
            "post_delay": 1000, "max_hit": 2,
        },
        "MacChromeRefresh80": confirm([424, 328, 439, 36],
            r"刷新.*消耗\s*80\s*信用[，, ]*是否确认刷新"),
        "ResourceRecycleConfirmDialog": {
            "next": ["ResourceRecycleConfirm", "MacChromeRecycleAccept"]},
        "MacChromeRecycleAccept": {
            **confirm([165, 320, 950, 70],
                r"即将收取(武陵|四号谷地).*资源回收站.*存放到.*仓库.*是否确认"),
            "action": "Click", "post_delay": 800,
            "next": ["ResourceRecycleConfirm"],
        },
        # The stock detail is a centered dialog. Close only this dialog when
        # the upstream service requests reselection after checking its price.
        "AutoStockpileBackToSelection": {
            **recognition("And", all_of=[
                text([172, 137, 218, 49], "购买物资"),
                text([461, 213, 199, 31], "弹性需求物资"),
                text([838, 463, 236, 60], "总计支付"),
                recognition("TemplateMatch", roi=[1048, 128, 65, 60],
                            template=["Common/Button/CloseButtonType2.png"], threshold=0.74),
            ], box_index=3),
            "action": {"type":"Click","param":{"target_offset":[8,8,-16,-16]}},
            "post_delay": 800,
        },
        "MacChromeGrowBack": back,
        "GrowthChamberSelectTarget": {"roi": [166, 227, 204, 272]},
        "GrowthChamberGrowViewIn": {"next": search},
        # Extraction reorders the list. Wait for the inventory update and
        # search independently, without extracting another plant on a miss.
        "GrowthChamberGrowBack": {
            "post_delay": 1600, "next": ["MacChromeSeedListReady"],
        },
        "MacChromeSeedListReady": {
            **picker, "next": ["GrowthChamberFindTargetBySeed",
                               "[JumpBack]MacChromeSeedSearch", "MacChromeGrowMissing"],
        },
        "GrowthChamberTargetNotFound": {
            **picker,
            "action": {"type": "Swipe", "param": {
                "begin": [230, 449, 5, 5], "end": [230, 331, 5, 5],
                "duration": 650, "end_hold": 300}},
            "post_delay": 550, "max_hit": 12,
        },
        "MacChromeGrowMissing": {
            **back, "next": ["MacChromeGrowReportMissing"], "timeout": 4000,
        },
        "MacChromeGrowReportMissing": {
            **recognition("And", all_of=["InGrowthChamber", "FacilityDetails"]),
            "action": "Custom", "custom_action": "FalseAction",
            "focus": {"Node.Recognition.Succeeded": "未找到可培养的指定材料，已退回培养舱"},
        },
        "MacChromeCabinClose": close("InGrowthChamber", "FacilityDetails"),
        "GrowthChamberExit": {
            **close("InGrowthChamber", "FacilityDetails"), "max_hit": 4,
            "next": ["InDijiangControlNexus", "GrowthChamberExit"], "timeout": 5000,
        },
        # Run the normal recovery sequence before starting any regional purchase.
        "AutoStockpileMain": {
            "action": "Custom", "custom_action": "SubTask",
            "custom_action_param": {"sub": ["SceneAnyEnterWorld"]},
            "next": original["AutoStockpileMain"]["next"],
        },
    }
    for region in ("Wuling", "ValleyIV"):
        reminder = "ResourceRecycleClickReminder" + region
        prompt = "ResourceRecycleClickCollectPrompt" + region
        # The cloud widget covers x=20..87 of the left-hand button.
        for i, x in enumerate((126, 101, 148, 118)):
            name = reminder if not i else reminder + str(i)
            nodes[name] = {
                **recognition("And", all_of=["InMapAny", text([1010, 619, 266, 100], "地区总览")]),
                "action": {"type": "Click", "param": {"target": [x, 54, 5, 6]}},
                "next": [prompt] + ([reminder + str(i+1)] if i < 3 else []),
                "post_delay": 1150, "timeout": 4500,
            }
    # Both actions remain governed by the user's original task switches.
    def yellow_button(old, *words):
        # At 1280x720 the exchange button starts at x=693, not in the
        # far-right Quick Add column. Keep their color checks separate.
        area = [670, 505, 260, 102] if old == "ReceptionRoomStartExchange" else [915, 455, 365, 240]
        return recognition("Or", any_of=[
            {"recognition": original[old]["recognition"]},
            recognition("And", all_of=[
                "InReceptionRoom",
                recognition("ColorMatch", roi=area, method=40,
                            lower=[20, 100, 145], upper=[36, 255, 255], count=1100, connected=True),
                text(area, *words),
            ], box_index=2),
        ])
    # On the cloud stream the red warning can contain zero pixels in the
    # upstream RGB interval. Read the drawer title and explicit capacity.
    full = recognition("And", all_of=[
        "InReceptionRoomCollectionClues",
        recognition("Or", any_of=[
            text([817, 152, 380, 241], "已达自有线索库容量上限"),
            text([984, 465, 293, 60], r"自有线索库容量\s*[：:]?\s*20\s*/\s*20$"),
            {"recognition": original["ReceptionRoomSendCluesClueCollectionFull"]["recognition"]},
        ]),
    ])
    nodes.update({
        # The cloud stream scored 0.865/0.880 for the two check marks.
        # Restrict the additional match to the collection drawer and label.
        "ReceptionRoomSendCluesClueCollectionCollect": {
            **recognition("Or", any_of=[
                {"recognition": original["ReceptionRoomSendCluesClueCollectionCollect"]["recognition"]},
                recognition("And", all_of=[
                    text([795, 15, 325, 112], "收集线索", "收集線索"),
                    recognition("ColorMatch", roi=[985, 392, 282, 107],
                                **original["YellowButtonBackground"]["recognition"]["param"]),
                    recognition("TemplateMatch", roi=[1160, 402, 98, 88],
                                template=["Common/Button/YellowConfirmButtonType2.png",
                                          "Common/Button/YellowConfirmButtonType2Hover.png"],
                                threshold=0.84),
                    text([1025, 410, 173, 73], "领取", "領取"),
                ], box_index=3),
            ]),
        },
        "ReceptionRoomSendCluesClueCollectionOpen": {
            "next": ["ReceptionRoomSendCluesClueCollectionFull", "MacChromeStillFull",
                     "ReceptionRoomSendCluesClueCollectionCollect", "InReceptionRoom"],
        },
        # First hit keeps the configured upstream gift rules. CollectClues
        # allows two visits. Never re-enter gifting on the second full drawer.
        "ReceptionRoomSendCluesClueCollectionFull": {
            **full, "max_hit": 1,
            "focus": {"Node.Recognition.Succeeded": "自有线索库已满，按当前赠予设置处理"},
        },
        "ReceptionRoomSendCluesClueCollectionFullClose": {"post_delay": 950},
        "MacChromeStillFull": {
            **close(full), "next": ["InReceptionRoom"], "max_hit": 1,
            "focus": {"Node.Recognition.Succeeded": "线索库仍满，跳过本次领取，继续基建"},
        },
        "ReceptionRoomSendCluesEntry": {
            **recognition("And", all_of=[
                "InReceptionRoom", {"recognition": original["ReceptionRoomSendCluesEntry"]["recognition"]},
            ], box_index=1),
            "post_delay": 900,
        },
        "ReceptionRoomNeedCollectCluesColor": {
            "recognition": {"type": "ColorMatch", "param": {
                **original["ReceptionRoomNeedCollectCluesColor"]["recognition"]["param"],
                "lower":[10, 190, 100], "count": 24,
            }},
        },
        "ReceptionRoomClueExchangeConfirm": {"post_delay": 1400},
        # When the library is full, start an available exchange before
        # requesting more clues. Recheck after filling or collecting.
        "ReceptionRoomViewIn": {
            "post_delay": 1100,
            "next": ["[JumpBack]ReceptionRoomStartExchange",
                     "[JumpBack]ReceptionRoomSetCluesQuickAdd",
                     "[JumpBack]ReceptionRoomCollectClues",
                     "[JumpBack]ReceptionRoomReceiveClues",
                     *original["ReceptionRoomViewIn"]["next"][4:]],
        },
        "ReceptionRoomSetCluesQuickAdd": {
            **yellow_button("ReceptionRoomSetCluesQuickAdd", "快速填入"),
            "post_delay": 1000, "max_hit": 2,
        },
        "ReceptionRoomStartExchange": {
            **yellow_button("ReceptionRoomStartExchange", "开展交流", "开始线索交流", "开始交流"),
            "post_delay": 950, "timeout": 8000,
            "next": ["[JumpBack]SceneNoticeRewardsConfirm", "MacChromeExchangeActive"],
            "focus": {"Node.PipelineNode.Failed": "已点击开展交流，未确认交流状态"},
        },
        "MacChromeExchangeActive": {
            **recognition("And", all_of=["InReceptionRoom", recognition("Or", any_of=[
                "ReceptionRoomExchangeInProgress", "ReceptionRoomExchangeCountdownText",
                text([580, 450, 695, 250], "交流中", "交流进行中")])]),
            "focus": {"Node.Recognition.Succeeded": "已确认线索交流进行中"},
        },
    })
    nodes["MacChromeSeedSearch"] = {
        **nodes["GrowthChamberTargetNotFound"], "max_hit": 16,
    }
    return nodes
