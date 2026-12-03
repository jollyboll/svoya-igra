from dataclasses import dataclass, field
import time, uuid

VALUES = [100, 200, 300, 400, 500]
MAX_PLAYERS = 8
QUESTION_SECONDS = 15
@dataclass
class Player:
    id: str
    name: str
    score: int = 0
    connected: bool = True
@dataclass
class Question:
    id: str
    category: str
    value: int
    text: str
    answer: str
    kind: str = "normal"
    used: bool = False
@dataclass
class Room:
    code: str
    host_id: str
    players: dict = field(default_factory=dict)
    questions: list = field(default_factory=list)
    status: str = "lobby"
    current_question: Question | None = None
    current_player_id: str | None = None
    buzzed_player_id: str | None = None
    buzz_deadline: float = 0
    buzz_locked: bool = False
    attempts: set = field(default_factory=set)
    cat_target_id: str | None = None
    auction_bids: dict = field(default_factory=dict)
    auction_winner_id: str | None = None
    last_error: str | None = None
    lock: object = field(default_factory=lambda: __import__("asyncio").Lock())
    host_connected: bool = False
    host_secret: str = ""
    created_at: float = field(default_factory=time.time)
def create_questions(raw):
    questions=[]
    for category in raw.get("categories", []):
        for item in category.get("questions", []):
            questions.append(Question(str(uuid.uuid4()), category["name"], int(item["value"]), item["text"], item["answer"], item.get("kind","normal")))
    return questions
def board(room):
    categories=list(dict.fromkeys(q.category for q in room.questions))
    return [{"category": c, "cells":[
        {"value":v,"question_id":(q.id if q else None),"used":(q.used if q else True),"kind":(q.kind if q else "normal")}
        for v in VALUES for q in [next((x for x in room.questions if x.category==c and x.value==v),None)]
    ]} for c in categories]
def public_state(room, viewer_id):
    q=room.current_question
    is_host=viewer_id==room.host_id
    return {
        "code":room.code,"status":room.status,
        "players":[{"id":p.id,"name":p.name,"score":p.score,"connected":p.connected} for p in room.players.values()],
        "board":board(room),"current_player_id":room.current_player_id,
        "question":({"category":q.category,"value":q.value,"text":q.text,"kind":q.kind,"id":q.id,
                     "answer":q.answer if is_host else None} if q else None),
        "buzzed_player_id":room.buzzed_player_id,"buzz_locked":room.buzz_locked,
        "buzz_remaining":max(0,int(room.buzz_deadline-time.time()+0.999)) if room.status in ("question","cat_answer") else 0,
        "attempts":list(room.attempts),"cat_target_id":room.cat_target_id,
        "auction_bids":room.auction_bids,"auction_winner_id":room.auction_winner_id,
        "last_error":room.last_error,"is_host":is_host,"viewer_id":viewer_id,
        "host_connected":room.host_connected
    }
def start_question(room, q):
    room.current_question=q; room.buzzed_player_id=None; room.buzz_locked=False
    room.buzz_deadline=time.time()+QUESTION_SECONDS; room.attempts.clear()
    room.cat_target_id=None; room.auction_bids.clear(); room.auction_winner_id=None
    room.last_error=None
    room.status={"cat":"cat_transfer","auction":"auction"}.get(q.kind,"question")
def clear_question(room):
    room.current_question=None; room.buzzed_player_id=None; room.buzz_locked=False
    room.attempts.clear(); room.cat_target_id=None; room.auction_bids.clear()
    room.auction_winner_id=None; room.last_error=None; room.status="playing"
def all_used(room):
    return all(q.used for q in room.questions)
