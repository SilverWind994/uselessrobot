import time
import requests
from dataclasses import dataclass
from typing import Optional, List, Dict, Any

from config import Config

# 群消息发送失败时，私聊通知管理员的冷却时间（秒），避免刷屏
NOTIFY_INTERVAL = 60
# 群消息发送失败后的重试间隔（秒）
RETRY_DELAY = 0.8


@dataclass
class Target:
    user_id: int
    group_id: int = 0
    is_group: bool = False

    @classmethod
    def from_data(cls, data: Dict[str, Any]) -> "Target":
        msg_type = data.get("message_type", "")
        if msg_type == "group":
            return cls(
                user_id=data["user_id"],
                group_id=data["group_id"],
                is_group=True
            )
        return cls(
            user_id=data["user_id"],
            group_id=0,
            is_group=False
        )


class MessageSender:
    def __init__(self, base_url: str = "http://localhost:3000"):
        self._base_url = base_url.rstrip("/")
        self._notified_at: Dict[int, float] = {}

    def _request(self, endpoint: str, payload: Dict[str, Any]):
        """发一次请求并判定成败，返回 (resp, ok, reason)；打印和通知由 _post 负责"""
        try:
            resp = requests.post(f"{self._base_url}/{endpoint}", json=payload, timeout=15)
        except requests.RequestException as e:
            return None, False, f"请求异常: {e}"
        # OneBot 出错有两种表现：HTTP 非 200，或 HTTP 200 但 status=failed / retcode!=0。
        # 不检查就会变成“发出去了但群里没反应”，排查起来毫无线索。
        if resp.status_code != 200:
            return resp, False, f"HTTP {resp.status_code}: {resp.text[:200]}"
        try:
            body = resp.json()
        except ValueError:
            return resp, False, f"非 JSON 返回: {resp.text[:120]}"
        if not isinstance(body, dict):
            return resp, True, ""
        status = str(body.get("status", "ok")).lower()
        try:
            retcode = int(body.get("retcode") or 0)
        except (TypeError, ValueError):
            retcode = -1
        # status=async 是部分实现（go-cqhttp 等）的异步成功返回，retcode 为 1，不算失败
        if status not in ("ok", "async") or (status == "ok" and retcode != 0):
            return resp, False, (f"status={status} retcode={retcode} "
                                 f"msg={body.get('message') or body.get('wording') or ''}")
        return resp, True, ""

    def _post(self, endpoint: str, payload: Dict[str, Any],
              retries: int = 0, notify: bool = True) -> Optional[requests.Response]:
        """发送请求；群消息失败时默认重试一次（NTQQ 偶发 sequence 错误、连续发送过快）"""
        resp, ok, reason = self._request(endpoint, payload)
        attempt = 0
        while not ok and attempt < retries:
            attempt += 1
            time.sleep(RETRY_DELAY)
            resp, ok, reason = self._request(endpoint, payload)
        if ok:
            return resp

        preview = ""
        msg = payload.get("message")
        if isinstance(msg, list) and msg:
            preview = str(msg[0].get("data", {}).get("text", ""))[:60]
        elif isinstance(msg, str):
            preview = msg[:60]
        print(f"[MessageSender] {endpoint} failed -> {reason} | msg={preview}")
        # 群消息被拒时 QQ 侧不会给任何反馈，私聊管理员一份错误，免得上群干等
        group_id = payload.get("group_id")
        if notify and endpoint == "send_group_msg" and group_id:
            self._notify_group_failure(
                group_id,
                f"[群消息发送失败] 群 {group_id}\n"
                f"返回：{reason}\n"
                f"内容开头：{preview or '（图片/非文本）'}")
        return resp

    def _notify_group_failure(self, group_id: int, text: str) -> None:
        """把群发送失败的原因私聊给管理员；同一群有冷却时间，避免刷屏"""
        admins = list(getattr(Config, "ADMIN_USER_IDS", []) or [])
        if not admins:
            return
        now = time.time()
        if now - self._notified_at.get(group_id, 0.0) < NOTIFY_INTERVAL:
            return
        self._notified_at[group_id] = now
        for admin in admins:
            self._post("send_private_msg", {
                "user_id": admin,
                "message": [{"type": "text", "data": {"text": text}}],
            })


    def _send_to_target(self, target: Target, message_segment: Dict[str, Any]) -> Optional[requests.Response]:
        if target.is_group:
            return self._post("send_group_msg", {
                "group_id": target.group_id,
                "message": [message_segment]
            }, retries=1)
        return self._post("send_private_msg", {
            "user_id": target.user_id,
            "message": [message_segment]
        })

    def _build_text_segment(self, text: str, at_user_id: Optional[int] = None) -> List[Dict[str, Any]]:
        segments = []
        if at_user_id is not None:
            segments.append({"type": "at", "data": {"qq": at_user_id}})
        segments.append({"type": "text", "data": {"text": text if at_user_id is None else f" {text}"}})
        return segments

    def send_text(self, target: Target, text: str, at_user_id: Optional[int] = None,
                  at_all: bool = False) -> Optional[requests.Response]:
        if not text:
            return None
        if at_all and target.is_group and at_user_id is None:
            return self._send_segments(target, [
                {"type": "at", "data": {"qq": "all"}},
                {"type": "text", "data": {"text": f" {text}"}},
            ])
        if at_user_id is not None:
            return self._send_segments(target, self._build_text_segment(text, at_user_id))
        return self._send_to_target(target, {"type": "text", "data": {"text": text}})

    def reply(self, ctx, text: str) -> None:
        """按指令上下文回复到对应会话（私聊/群）"""
        self.send_text(Target.from_data(ctx.raw_data), text)

    def send_text_to_group_with_at(self, group_id: int, user_id: int, text: str) -> None:
        self.send_text(Target(user_id=user_id, group_id=group_id, is_group=True), text, at_user_id=user_id)

    def send_image(self, target: Target, file_path: str) -> None:
        if not file_path:
            return
        self._send_to_target(target, {"type": "image", "data": {"file": file_path}})

    def send_video(self, target: Target, file_path: str) -> None:
        if not file_path:
            return
        self._send_to_target(target, {"type": "video", "data": {"file": file_path}})

    def send_voice(self, target: Target, file_path: str) -> None:
        if not file_path:
            return
        self._send_to_target(target, {"type": "record", "data": {"file": file_path}})

    def _send_segments(self, target: Target, segments: List[Dict[str, Any]]) -> Optional[requests.Response]:
        if target.is_group:
            return self._post("send_group_msg", {
                "group_id": target.group_id,
                "message": segments
            }, retries=1)
        return self._post("send_private_msg", {
            "user_id": target.user_id,
            "message": segments
        })

    def send_poke_to_group(self, user_id: int, group_id: int) -> None:
        self._post("group_poke", {"group_id": group_id, "user_id": user_id})

    def send_poke_to_private(self, user_id: int) -> None:
        self._post("friend_poke", {"user_id": user_id})

    def get_group_members(self, group_id: int) -> Optional[requests.Response]:
        return self._post("get_group_member_list", {"group_id": group_id, "no_cache": True})

    def get_group_member_info(self, group_id: int, user_id: int) -> Optional[requests.Response]:
        return self._post("get_group_member_info", {
            "group_id": group_id, "user_id": user_id, "no_cache": True
        })
