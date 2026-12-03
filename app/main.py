import asyncio, json, os, secrets, time
from pathlib import Path
from io import BytesIO
import base64
import qrcode
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException, Request
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel
from app.game import Room, Player, create_questions, public_state, start_question, clear_question, MAX_PLAYERS, all_used

BASE=Path(__file__).resolve().parent.parent
with (BASE/"questions.json").open(encoding="utf-8") as f: QUESTION_DATA=json.load(f)
app=FastAPI(title="Своя Игра")
# Static GitHub Pages client calls this API. Wildcard CORS is intentional for this test build.
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
rooms={}
connections={}
app.mount("/svoya-assets",StaticFiles(directory=BASE/"static"),name="svoya-assets")
def base_url():
    return os.getenv("GAME_BASE_URL","http://localhost:8000").rstrip("/")
def client_url():
    return os.getenv("CLIENT_BASE_URL", "http://localhost:8000").rstrip("/")
def room_code():
    while True:
        c=f"{secrets.randbelow(9000)+1000}"
        if c not in rooms: return c
async def broadcast(code):
    room=rooms.get(code)
    if not room: return
    for client_id, ws in list(connections.get(code,{}).items()):
        try: await ws.send_json({"type":"state","state":public_state(room,client_id)})
        except Exception: pass
async def event(code, payload):
    for ws in list(connections.get(code,{}).values()):
        try: await ws.send_json(payload)
        except Exception: pass
@app.get("/")
async def home(): return FileResponse(BASE/"portal.html")
@app.get("/svoya")
@app.get("/svoya/")
async def svoya_home(): return FileResponse(BASE/"static/index.html")
@app.get("/health")
async def health(): return {"ok":True,"rooms":len(rooms)}
@app.post("/api/create")
async def create(request: Request):
    code=room_code(); token=secrets.token_urlsafe(24)
    room=Room(code,token,questions=create_questions(QUESTION_DATA),host_secret=token)
    rooms[code]=room; connections[code]={}
    # The portal and game are served from this same VM. GAME_BASE_URL can
    # override the public origin when a domain/reverse proxy is configured.
    public_base=os.getenv("GAME_BASE_URL", str(request.base_url)).strip().rstrip("/")
    link=f"{public_base}/svoya/?room={code}"
    qr=qrcode.make(link); buf=BytesIO(); qr.save(buf,format="PNG")
    return {"code":code,"host_token":token,"join_url":link,"qr":"data:image/png;base64,"+base64.b64encode(buf.getvalue()).decode()}
class JoinPayload(BaseModel):
    code: str
    name: str
@app.post("/api/join")
async def join(payload:JoinPayload):
    code=payload.code.strip()
    name=payload.name.strip()[:20]
    room=rooms.get(code)
    if not room: raise HTTPException(404,"Комната не найдена")
    async with room.lock:
        if room.status!="lobby": raise HTTPException(409,"Игра уже началась")
        if not name: raise HTTPException(400,"Введите ник")
        if len(room.players)>=MAX_PLAYERS: raise HTTPException(409,"Комната заполнена (8 игроков)")
        pid=secrets.token_urlsafe(16)
        room.players[pid]=Player(pid,name)
    await broadcast(code)
    return {"code":code,"player_id":pid}
@app.websocket("/ws/{code}/{client_id}")
async def ws_endpoint(ws:WebSocket,code:str,client_id:str):
    room=rooms.get(code)
    if not room or (client_id!=room.host_id and client_id not in room.players):
        await ws.close(code=1008); return
    await ws.accept()
    connections.setdefault(code,{})[client_id]=ws
    player=room.players.get(client_id)
    if player: player.connected=True
    if client_id==room.host_id: room.host_connected=True
    await broadcast(code)
    try:
        while True:
            msg=await ws.receive_json()
            action=msg.get("action",""); data=msg.get("data") or {}
            is_host=client_id==room.host_id
            async with room.lock:
                # Host-only administrative actions
                if action in ("start_game","judge","cat_transfer","auction_finish","finish_question","score_adjust","end_game") and not is_host:
                    continue
                if action=="start_game":
                    if room.status=="lobby" and room.players:
                        room.status="playing"
                        room.current_player_id=next(iter(room.players))
                elif action=="select_cell":
                    if is_host or not player or room.status!="playing" or client_id!=room.current_player_id: continue
                    q=next((x for x in room.questions if x.id==data.get("question_id") and not x.used),None)
                    if q:
                        q.used=True; start_question(room,q)
                elif action=="buzz":
                    if not player or room.status!="question" or room.buzz_locked or time.time()>room.buzz_deadline or client_id in room.attempts: continue
                    room.attempts.add(client_id); room.buzzed_player_id=client_id; room.buzz_locked=True
                elif action=="judge":
                    if room.status not in ("question","cat_answer") or not room.current_question: continue
                    result=data.get("result")
                    if result not in ("correct","wrong"): continue
                    q=room.current_question
                    target_id=room.cat_target_id if room.status=="cat_answer" else room.buzzed_player_id
                    target=room.players.get(target_id)
                    if not target: continue
                    if result=="correct":
                        target.score+=q.value
                        room.current_player_id=target.id
                        clear_question(room)
                    else:
                        target.score-=q.value
                        if room.status=="cat_answer":
                            clear_question(room)
                        else:
                            room.buzzed_player_id=None; room.buzz_locked=False; room.status="question"
                            room.last_error=f"{target.name} ответил неверно. Другие игроки могут нажать баззер."
                elif action=="cat_transfer":
                    if room.status!="cat_transfer": continue
                    target=data.get("target_id")
                    if target not in room.players or target==room.current_player_id: continue
                    room.cat_target_id=target; room.buzzed_player_id=target
                    room.status="cat_answer"; room.buzz_locked=True
                elif action=="auction_bid":
                    if not player or room.status!="auction": continue
                    amount=data.get("amount")
                    if type(amount) is not int or amount<=0 or amount>player.score: continue
                    room.auction_bids[client_id]=amount
                elif action=="auction_finish":
                    if room.status!="auction": continue
                    if not room.auction_bids:
                        clear_question(room)
                    else:
                        winner=max(room.auction_bids,key=lambda pid:room.auction_bids[pid])
                        bid=room.auction_bids[winner]
                        room.players[winner].score-=bid
                        room.auction_winner_id=winner; room.buzzed_player_id=winner
                        room.status="question"; room.buzz_locked=True
                        room.attempts.add(winner)
                elif action=="finish_question":
                    if room.current_question: clear_question(room)
                elif action=="score_adjust":
                    pid=data.get("player_id"); delta=data.get("delta")
                    if pid in room.players and type(delta) is int and -5000<=delta<=5000:
                        room.players[pid].score+=delta
                elif action=="end_game":
                    room.status="finished"; room.current_question=None
            await broadcast(code)
    except WebSocketDisconnect:
        connections.get(code,{}).pop(client_id,None)
        if player: player.connected=False
        if client_id==room.host_id: room.host_connected=False
        await broadcast(code)

@app.on_event("startup")
async def startup():
    async def monitor():
        while True:
            await asyncio.sleep(.2)
            for code, room in list(rooms.items()):
                if room.status=="question" and not room.buzz_locked and time.time()>=room.buzz_deadline:
                    room.buzz_locked=True; room.last_error="Время ответа истекло"
                    await broadcast(code)
    asyncio.create_task(monitor())
