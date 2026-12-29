#!/usr/bin/env python3
"""MaaFramework AgentServer callbacks for the Mac Chrome transaction tasks."""
import ctypes as c
import json
import re
import sys
import time
from contextlib import contextmanager
from pathlib import Path

from task_overrides import CREDIT_ITEMS_NODE, TRADE_LINE

P, S, B, I, N = c.c_void_p, c.c_char_p, c.c_uint8, c.c_int32, c.c_int64
Rect = I * 4
RectPointer = c.POINTER(Rect)
SHELF_CAPTIONS = ([70, 255, 1140, 49], [70, 450, 1140, 61])
PURCHASE_HEADER = [170, 135, 180, 46]
PURCHASE_TITLE = [478, 185, 310, 31]
PURCHASE_QUANTITY = [370, 500, 26, 33]
PURCHASE_STOCK = [475, 240, 88, 35]
PURCHASE_STATUS = [545, 486, 190, 54]
PURCHASE_TOTAL = [1004, 500, 54, 32]
PURCHASE_CONFIRM = [900, 550, 190, 65]
PURCHASE_CLOSE = (1082, 156)
PRIORITY_IDS = {"item_diamond", "item_gachabyproducts_weapongold"}
POLICY = json.loads(Path(__file__).with_name("credit.json").read_text())
REFILL_LIMIT = POLICY["stop_below"]
SUCCEEDED = 3000


def as_json(value):
    return json.dumps(value, ensure_ascii=False).encode()


def plain_text(value):
    if not isinstance(value, dict):
        if isinstance(value, list):
            for child in reversed(value):
                found = plain_text(child)
                if found is not None:
                    return found
        return None
    if isinstance(value.get("text"), str):
        return value["text"]
    return plain_text(value.get("best") or value.get("detail"))


def shelf_slot(y, x, item):
    # Snap OCR caption centers to the fixed two-row PC grid. Duplicates
    # at different discounts are separate offers.
    return (item, y >= 290, round((x - 156) / 161))


class ShelfChanged(RuntimeError):
    pass


class Maa:
    def __init__(self, directory):
        server = c.CDLL(str(directory / "maafw/libMaaAgentServer.dylib"))

        def bind(name, result, *types):
            function = getattr(server, "Maa" + name)
            function.restype = result
            function.argtypes = types
            return function

        self.stopping = bind("TaskerStopping", B, P)
        self.running = bind("TaskerRunning", B, P)
        self.get_tasker = bind("ContextGetTasker", P, P)
        self.get_controller = bind("TaskerGetController", P, P)
        self.get_node = bind("ContextGetNodeData", B, P, S, P)
        self.run_reco = bind("ContextRunRecognition", N, P, S, S, P)
        self.run_direct = bind("ContextRunRecognitionDirect", N, P, S, S, P)
        self.run_task = bind("ContextRunTask", N, P, S, S)
        self.post_cap = bind("ControllerPostScreencap", N, P)
        self.post_click = bind("ControllerPostClick", N, P, I, I)
        self.wait = bind("ControllerWait", I, P, N)
        self.cached = bind("ControllerCachedImage", B, P, P)
        self.get_detail = bind("TaskerGetRecognitionDetail", B, P, N, P, P, P, P, P, P, P)
        self.make_image = bind("ImageBufferCreate", P)
        self.free_image = bind("ImageBufferDestroy", None, P)
        self.make_string = bind("StringBufferCreate", P)
        self.free_string = bind("StringBufferDestroy", None, P)
        self.get_string = bind("StringBufferGet", S, P)
        self.set_string = bind("StringBufferSet", B, P, S)

        reco_callback = c.CFUNCTYPE(B, P, N, S, S, S, P, RectPointer, P, RectPointer, P)
        action_callback = c.CFUNCTYPE(B, P, N, S, S, S, N, RectPointer, P)
        self.trade = reco_callback(self.trade_maximum)
        self.purchase = action_callback(self.buy_credits)
        self.register_reco = bind("AgentServerRegisterCustomRecognition", B, S, reco_callback, P)
        self.register_action = bind("AgentServerRegisterCustomAction", B, S, action_callback, P)
        self.start = bind("AgentServerStartUp", B, S)
        self.join = bind("AgentServerJoin", None)
        self.names = json.loads((directory / "locales/interface/zh_cn.json").read_text())

    @contextmanager
    def string(self):
        buffer = self.make_string()
        try:
            yield buffer
        finally:
            self.free_string(buffer)

    @contextmanager
    def frame(self, controller):
        image = self.make_image()
        try:
            if self.wait(controller, self.post_cap(controller)) != SUCCEEDED or not self.cached(controller, image):
                raise RuntimeError("游戏画面获取失败")
            yield image
        finally:
            self.free_image(image)

    def result(self, ctx, recognition):
        if recognition <= 0:
            return None
        box, hit = Rect(), B()
        with self.string() as detail:
            if not self.get_detail(self.get_tasker(ctx), recognition, None, None,
                                   c.byref(hit), c.byref(box), detail, None, None) or not hit.value:
                return None
            return tuple(box), json.loads(self.get_string(detail) or b"null")

    def run(self, ctx, image, node, override=None):
        return self.result(ctx, self.run_reco(ctx, node.encode(), as_json(override or {}), image))

    def direct(self, ctx, image, algorithm, params):
        return self.result(ctx, self.run_direct(ctx, algorithm.encode(), as_json(params), image))

    def ocr(self, ctx, image, region, expected, only_rec=False):
        return self.direct(ctx, image, "OCR", {
            "roi": region, "expected": [expected], "only_rec": only_rec, "threshold": 0.8,
        })

    def number(self, ctx, image, region):
        result = self.ocr(ctx, image, region, r"^[0-9]+$", only_rec=True)
        value = plain_text(result[1]) if result else None
        return int(value) if value is not None and re.fullmatch(r"[0-9]+", value) else None

    def click(self, controller, point):
        self.check_active()
        if self.wait(controller, self.post_click(controller, *point)) != SUCCEEDED:
            raise RuntimeError("点击未成功")

    def trade_maximum(self, ctx, _task, _node, _name, _params, image, _roi, _arg,
                      out_box, out_detail):
        try:
            handle = self.run(ctx, image, "MacChromeTradeHandle")
            if not handle:
                return False
            x, y, width, height = handle[0]
            if x + width // 2 < 1150:
                return False
            # The track moved up by 11px between two captures. Anchor the
            # limit to its handle and read the full quantity label above it.
            maximum = self.number(ctx, image, [1170, y + height // 2 - 12, 57, 24])
            line = self.ocr(ctx, image, TRADE_LINE, r"本次交易份数\s*[0-9]+$")
            text = plain_text(line[1]) if line else ""
            count = re.search(r"本次交易份数\s*([0-9]+)$", text or "")
            current = int(count[1]) if count else None
            if current is None or current <= 0 or current != maximum:
                return False
            out_box.contents[:] = TRADE_LINE
            return self.set_string(out_detail, as_json({"current": current, "maximum": maximum}))
        except Exception as error:
            print(f"据点数量识别失败：{error}", flush=True)
            return False

    def selected_items(self, ctx):
        with self.string() as node:
            if not self.get_node(ctx, CREDIT_ITEMS_NODE.encode(), node):
                raise RuntimeError("找不到补购商品选项")
            params = json.loads(self.get_string(node))
        prefix = "IconRecognition.item_ids."
        return {k.removeprefix(prefix) for k, value in (params.get("attach") or {}).items()
                if k.startswith(prefix) and value is True} - PRIORITY_IDS

    def shelf(self, ctx, image):
        if not self.run(ctx, image, "CreditShoppingScanItemTabSelected"):
            return None
        result = self.run(ctx, image, "CreditShoppingReserveCreditOCRInternal")
        text = plain_text(result[1]) if result else None
        return int(text) if text is not None and re.fullmatch(r"[0-9]+", text) else None

    def shelf_items(self, ctx, image, item_ids):
        # PC layout at controller resolution. Icons can score below the Go
        # classifier's threshold even when the two caption strips are legible.
        catalog = {self.names["iconRecognition.name." + item]: item for item in item_ids}
        cards = set()
        readable = False
        for region in SHELF_CAPTIONS:
            result = self.ocr(ctx, image, region, ".+")
            if not result:
                continue
            for record in result[1].get("filtered", []):
                text = re.sub(r"\s+", "", record.get("text", ""))
                if not text or text.isdigit():
                    continue
                readable = True
                item = catalog.get(text)
                if item is None:
                    continue
                x, y, w, h = record["box"]
                # Select the picture above the caption, never the refresh button.
                cards.add((y + h // 2 - 88, x + w // 2, item))
        if item_ids == PRIORITY_IDS:
            # A skipped caption in a whole-row pass must not hide a priority card.
            occupied = {shelf_slot(y, x, item)[1:] for y, x, item in cards}
            for row, y in enumerate((270, 463)):
                for col in range(7):
                    if (row, col) in occupied:
                        continue
                    x = 156 + 161 * col
                    result = self.ocr(ctx, image, [x-74, y-13, 149, 49 if row == 0 else 61],
                                      "^(嵌晶玉|武库配额)$")
                    item = catalog.get(plain_text(result[1])) if result else None
                    if item:
                        cards.add((y-88, x, item))
                        readable = True
        if not readable:
            raise RuntimeError("两排商品名都无法识别，请检查货架画面")
        return sorted(cards)

    def wait_for_shelf(self, ctx, controller):
        for _ in range(10):
            with self.frame(controller) as image:
                balance = self.shelf(ctx, image)
                if balance is not None:
                    return balance
            time.sleep(0.2)
        raise RuntimeError("无法确认信用点货架和余额")

    def quotes(self, ctx, controller, ids, rates=None):
        if not ids:
            return []
        with self.frame(controller) as image:
            if self.shelf(ctx, image) is None:
                raise RuntimeError("未处于信用交易所")
            cards = self.shelf_items(ctx, image, ids)
        if ids == PRIORITY_IDS:
            labels = [self.names["iconRecognition.name." + item] for _, _, item in cards]
            print("货架必买商品：" + ("、".join(labels) or "未识别到"), flush=True)
        prices = []
        seen = set()
        for y, x, item in cards:
            slot = shelf_slot(y, x, item)
            if slot in getattr(self, "spent_slots", ()):
                continue
            if rates and slot not in rates:
                continue
            if slot in seen:
                continue
            seen.add(slot)
            quote = self.open_quote(ctx, controller, x, y, item)
            if quote is None:
                if hasattr(self, "spent_slots"):
                    self.spent_slots.add(slot)
                continue
            price, _, _ = quote
            prices.append((price, y, x, item))
            self.click(controller, PURCHASE_CLOSE)
            self.wait_for_shelf(ctx, controller)
        if rates and set(rates) - seen - self.spent_slots:
            raise ShelfChanged("折扣位置已变动")
        return prices

    def open_quote(self, ctx, controller, x, y, item):
        label = self.names["iconRecognition.name." + item]
        self.click(controller, (x, y))
        for attempt in range(7):
            time.sleep(0.18)
            with self.frame(controller) as image:
                if not self.ocr(ctx, image, PURCHASE_HEADER, "购买商品"):
                    continue
                if not self.ocr(ctx, image, PURCHASE_TITLE, "^" + re.escape(label) + "$"):
                    if attempt < 6:
                        continue
                    self.click(controller, PURCHASE_CLOSE)
                    raise ShelfChanged(f"购买弹窗商品与目标「{label}」不一致")
                stock_read = self.ocr(ctx, image, PURCHASE_STOCK, r"库存\s*[0-9]+$")
                stock_text = plain_text(stock_read[1]) if stock_read else ""
                match = re.search(r"库存\s*([0-9]+)$", stock_text or "")
                stock = int(match[1]) if match else None
                sold = stock == 0 or self.ocr(ctx, image, PURCHASE_STATUS, "已售罄")
                unavailable = self.ocr(ctx, image, PURCHASE_CONFIRM, "^无法购买$") if not sold else None
                if unavailable and stock:
                    raise RuntimeError("仍有库存但无法购买，禁止刷新")
                if unavailable and stock is None:
                    self.refresh_blocked = True
                if sold or unavailable:
                    reason = "已售罄" if sold else "当前无法购买"
                    print(f"「{label}」{reason}，跳过该商品格", flush=True)
                    self.click(controller, PURCHASE_CLOSE)
                    self.wait_for_shelf(ctx, controller)
                    return None
                price = self.number(ctx, image, PURCHASE_TOTAL)
                quantity = self.number(ctx, image, PURCHASE_QUANTITY)
                if not price or quantity != 1:
                    continue
                button = self.ocr(ctx, image, PURCHASE_CONFIRM, "^确认购买$")
                background = self.run(ctx, image, "YellowButtonBackground") if button else None
                if background:
                    bx, by, bw, bh = button[0]
                    rx, ry, rw, rh = background[0]
                    point = (bx + bw // 2, by + bh // 2)
                    if rx <= point[0] < rx + rw and ry <= point[1] < ry + rh:
                        return price, point, stock
                # A disabled confirm is normal only if this card is too costly.
                # The final re-open must still see a clickable button.
                if attempt == 6:
                    return price, None, stock
        # A sold-out tile may leave us on the shelf. Other states need review.
        with self.frame(controller) as image:
            if self.shelf(ctx, image) is not None:
                raise ShelfChanged("点击商品后未出现弹窗")
        raise RuntimeError(f"无法核对「{label}」的单份购买价格")

    def discount_plan(self, ctx, controller):
        # Slot-specific: two copies of the same item may have different discounts.
        with self.frame(controller) as image:
            if self.shelf(ctx, image) is None:
                raise RuntimeError("折扣扫描前未确认信用交易所")
            ids = {key.split(".", 2)[2] for key in self.names if key.startswith("iconRecognition.name.item_")}
            cards = self.shelf_items(ctx, image, ids)
            slots = {(y > 290, round((x-156)/161)): (y, x, item) for y, x, item in cards}
            discounts = {}
            for row, top in enumerate((97, 290)):
                strip = self.ocr(ctx, image, [70, top, 1140, 42 if row == 0 else 54], ".+")
                if strip:
                    for rec in strip[1].get("filtered", []):
                        match = re.fullmatch(r"[-−－]?(\d{1,2})[%％]", re.sub(r"\s+", "", rec["text"]))
                        x, _, w, _ = rec["box"]
                        if match:
                            discounts[(row, round((x+w/2-202)/161))] = int(match[1])
                # A yellow tag without readable text must never authorize a refresh.
                for col in range(7):
                    key = (row, col)
                    if key in discounts:
                        continue
                    roi = [175+161*col, top+2, 54, 36 if row == 0 else 49]
                    if self.direct(ctx, image, "ColorMatch", dict(roi=roi, method=40,
                            lower=[19, 130, 180], upper=[34, 255, 255], count=360)):
                        badge = self.ocr(ctx, image, roi, r"\d", only_rec=True)
                        value = plain_text(badge[1]) if badge else ""
                        match = re.fullmatch(r"[-−－]?(\d{1,2})[%％]", (value or "").replace(" ", ""))
                        if not match:
                            raise RuntimeError("折扣标识不明确，禁止刷新")
                        discounts[key] = int(match[1])
            if any(key not in slots for key in discounts):
                raise RuntimeError("折扣商品名称不完整，禁止刷新")
            return {shelf_slot(*slots[key]): rate for key, rate in discounts.items()}

    def refresh(self, ctx, controller, balance):
        if not POLICY["allow_refresh"] or balance <= POLICY["refresh_above"]:
            return None
        with self.frame(controller) as image:
            if self.shelf(ctx, image) != balance:
                raise RuntimeError("刷新前余额变化")
            button = self.run(ctx, image, "RefreshText")
            cost = self.run(ctx, image, "RefreshCost")
            if not button or not cost or plain_text(cost[1]) != "80":
                print("未确认刷新价格为 80，跳过刷新", flush=True)
                return None
            x, y, w, h = button[0]
            self.click(controller, (x+w//2, y+h//2))
        confirmed = False
        for _ in range(15):
            time.sleep(0.3)
            with self.frame(controller) as image:
                current = self.shelf(ctx, image)
                if current == balance-80:
                    time.sleep(0.65)
                    return current
                if current is not None and current != balance:
                    raise RuntimeError("刷新扣费异常")
                if not confirmed:
                    button = self.run(ctx, image, "MacChromeRefresh80")
                    if button:
                        x, y, w, h = button[0]
                        point = (x+w//2, y+h//2)
                        if not (730 <= point[0] < 823 and 432 <= point[1] < 483):
                            raise RuntimeError("信用点刷新确认位置异常")
                        self.click(controller, point)
                        confirmed = True
        raise RuntimeError("未确认刷新结果，不再发起刷新")

    def check_active(self):
        tasker = self.active_tasker
        if not tasker or not self.running(tasker) or self.stopping(tasker):
            raise RuntimeError("任务已停止，取消后续操作")

    def buy_credits(self, ctx, _task, _node, _name, _params, _reco, _box, _arg):
        try:
            self.active_tasker = self.get_tasker(ctx)
            return self.buy_from_shelf(ctx)
        except Exception as error:
            print(f"信用点购物停止：{error}", flush=True)
            return False
        finally:
            self.active_tasker = None

    def buy_from_shelf(self, ctx):
        controller = self.get_controller(self.get_tasker(ctx))
        other_items = self.selected_items(ctx)
        balance = self.wait_for_shelf(ctx, controller)
        self.refresh_blocked = False
        self.spent_slots = set()
        purchases = 0
        refreshed = False
        rebuilds = 0
        while True:
            try:
                clear = True
                for phase in ("必买", "折扣", "补购"):
                    priority = phase == "必买"
                    if not priority and balance < REFILL_LIMIT:
                        break
                    rates = {}
                    if priority:
                        items = PRIORITY_IDS
                    elif phase == "折扣":
                        rates = {slot: rate for slot, rate in self.discount_plan(ctx, controller).items()
                                 if slot[0] not in PRIORITY_IDS}
                        items = {slot[0] for slot in rates}
                    else:
                        if (POLICY["allow_refresh"] and clear and not self.refresh_blocked
                                and not refreshed and balance > POLICY["refresh_above"]):
                            if set(self.discount_plan(ctx, controller)) - self.spent_slots:
                                raise ShelfChanged("刷新前仍有未处理的折扣格")
                            refreshed = True
                            after = self.refresh(ctx, controller, balance)
                            if after is not None:
                                if after != balance - 80:
                                    raise RuntimeError("刷新扣费不符")
                                self.spent_slots.clear()
                                balance = after
                                print(f"刷新已确认，余额 {balance}，重新扫描", flush=True)
                                break
                        items = other_items
                    if not items:
                        continue
                    queue = self.quotes(ctx, controller, items, rates) if rates else self.quotes(ctx, controller, items)
                    queue.sort(key=lambda q: (-rates.get(shelf_slot(*q[1:]), 0), *q))
                    print(f"{phase}队列已生成，共 {len(queue)} 格", flush=True)
                    while queue and (priority or balance >= REFILL_LIMIT):
                        price, y, x, item = queue[0]
                        if price > balance:
                            clear = False
                            queue.pop(0)
                            continue
                        if purchases >= 32:
                            raise RuntimeError("已达到本轮购物次数上限")
                        verified = self.open_quote(ctx, controller, x, y, item)
                        if verified is None:
                            self.spent_slots.add(shelf_slot(y, x, item))
                            queue.pop(0)
                            continue
                        if verified[0] != price or verified[1] is None:
                            raise RuntimeError("确认前的货架状态或实付金额已改变")
                        self.click(controller, verified[1])
                        self.finish_purchase(ctx, controller)
                        new_balance = self.wait_for_shelf(ctx, controller)
                        if new_balance != balance - price:
                            raise RuntimeError(f"本次扣费结果待核对，余额从 {balance} 变为 {new_balance}")
                        purchases += 1
                        balance = new_balance
                        if verified[2] == 1:
                            self.spent_slots.add(shelf_slot(y, x, item))
                            queue.pop(0)
                        print(f"已购 {self.names['iconRecognition.name.' + item]}，支付 {price}，余额 {balance}", flush=True)
                else:
                    break
                if balance < REFILL_LIMIT:
                    break
            except ShelfChanged:
                if rebuilds >= 1:
                    raise
                rebuilds += 1
                self.spent_slots.clear()
                balance = self.wait_for_shelf(ctx, controller)
                print("商品位置变化，重新建立队列", flush=True)
        print(f"信用点购物结束，余额 {balance}", flush=True)
        return True

    def finish_purchase(self, ctx, controller):
        for _ in range(12):
            time.sleep(0.2)
            with self.frame(controller) as image:
                if self.shelf(ctx, image) is not None:
                    return
                if self.run(ctx, image, "CreditShoppingClaimConfirm"):
                    self.check_active()
                    self.run_task(ctx, b"CreditShoppingClaimConfirm", as_json({
                        "CreditShoppingClaimConfirmClick": {"next": []},
                    }))
                    return
        raise RuntimeError("提交购买后没有识别到结算，停止重试")

    def serve(self, identifier):
        if not self.register_reco(b"MacChromeTradeAtMaximum", self.trade, None):
            raise RuntimeError("无法注册据点交易识别")
        if not self.register_action(b"MacChromeCreditBuy", self.purchase, None):
            raise RuntimeError("无法注册信用点购物动作")
        if not self.start(identifier.encode()):
            raise RuntimeError("无法启动 Mac Chrome 任务代理")
        self.join()


if __name__ == "__main__":
    Maa(Path(__file__).resolve().parent.parent).serve(sys.argv[1])
