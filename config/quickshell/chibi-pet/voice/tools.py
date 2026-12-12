"""Bridge voice requests to the existing pet broker, preserving approvals."""
import asyncio
import json
import os
from google.genai import types

def declarations():
    return [types.Tool(function_declarations=[types.FunctionDeclaration(
        name='ask_agent', behavior='NON_BLOCKING',
        description='Delegate a task requiring files, tools or coding to the selected desktop agent. The user may need to approve actions.',
        parameters=types.Schema(type=types.Type.OBJECT, properties={
            'prompt': types.Schema(type=types.Type.STRING, description='The complete task for the agent')
        }, required=['prompt']))])]

async def run(name, args):
    if name != 'ask_agent':
        return 'Этот инструмент недоступен.'
    prompt = str(args.get('prompt', '')).strip()
    if not prompt:
        return 'Задача пуста.'
    socket = os.path.join(os.environ.get('XDG_RUNTIME_DIR', '/tmp'), f'chibi-pet-{os.getuid()}', 'broker.sock')
    try:
        reader, writer = await asyncio.open_unix_connection(socket)
        writer.write((json.dumps({'action':'message','text':prompt}, ensure_ascii=False)+'\n').encode())
        await writer.drain()
        try:
            while line := await asyncio.wait_for(reader.readline(), timeout=320):
                data = json.loads(line)
                event = data.get('event')
                if event in ('permission', 'permission_cleared', 'status'):
                    print(json.dumps({'event':'agent_event', 'data':data},ensure_ascii=False), flush=True)
                if event == 'done':
                    print(json.dumps({'event':'voice_agent_result', 'status':'done'},ensure_ascii=False), flush=True)
                    return data.get('result', {}).get('text') or 'Задача завершена без текстового ответа.'
                if event == 'cancelled':
                    print(json.dumps({'event':'voice_agent_result', 'status':'cancelled'},ensure_ascii=False), flush=True)
                    return 'Задача отменена.'
                if event == 'error' or data.get('ok') is False:
                    print(json.dumps({'event':'voice_agent_result', 'status':'error'},ensure_ascii=False), flush=True)
                    return 'Ошибка агента: ' + str(data.get('error','неизвестная ошибка'))
            return 'Связь с агентом прервалась.'
        finally:
            writer.close()
            await writer.wait_closed()
    except (OSError, ValueError, asyncio.TimeoutError) as e:
        return 'Не удалось связаться с агентом: ' + str(e)
