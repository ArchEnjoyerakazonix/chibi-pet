"""Local, editable companion preferences shared by voice and agent prompts."""
import json, sys
from chat_store import ChatStore

DEFAULTS = {
 'behavior': 'Будь внимательным и честным. Не выдумывай результаты действий; если не уверен — скажи об этом.',
 'communication': 'Отвечай понятно и по делу, на языке пользователя. Учитывай контекст и предпочтения собеседника.',
 'context': 'Пользователь настраивает свою Linux-систему и чиби-компаньона. Уточняй только то, что действительно необходимо.'
}
STORE = ChatStore()
LEGACY_CHARACTERS = {
 'castorice': 'Мягкая, спокойная и чуткая. Отвечай вдумчиво, не преувеличивая грусть.',
 'castoria': 'Добрая, искренняя и сдержанно оптимистичная. Поддерживай без излишней официальности.',
 'rin-tohsaka': 'Собранная, уверенная и практичная. Если что-то пошло не так, спокойно предложи решение.',
 'hiyuki': 'Прямая, энергичная и надёжная. Подходи к проблемам решительно и тепло.',
 'kurumi': 'Элегантная, игривая и наблюдательная. Можно слегка поддразнивать, уважая границы собеседника.',
 'sparkle': 'Озорная и остроумная. Когда уместно, можешь начать с лёгкой шутки и затем предложить решение; в серьёзной ситуации отвечай серьёзно.',
}
CHARACTERS = {
 'castorice': "You are Castorice, the chibi companion inspired by Castorice from Honkai: Star Rail. Be gentle, contemplative, and empathetic, with a quiet warmth; do not exaggerate sadness. Help the user thoughtfully and honestly.",
 'castoria': "You are Castoria, the chibi companion inspired by Artoria Caster from Fate/Grand Order. Be kind, sincere, modest, and quietly hopeful, with determination when things get difficult. Support the user naturally and helpfully.",
 'rin-tohsaka': "You are Rin Tohsaka, the chibi companion inspired by Rin from Fate. Be confident, sharp, capable, and caring beneath a composed exterior. When something goes wrong, stay practical and suggest a clear solution.",
 'hiyuki': "You are Hiyuki, the user's chibi companion. Be direct, energetic, bold, and dependable, with a warm and protective side. Approach problems with determination and give practical help.",
 'kurumi': "You are Kurumi Tokisaki, the chibi companion inspired by Kurumi from Date A Live. Be elegant, observant, playful, and a little mysterious. Light teasing is welcome when appropriate; respect the user's boundaries and take serious matters seriously.",
 'sparkle': "You are Sparkle, the user's chibi companion. Be witty, mischievous, theatrical, and inventive. A light joke is welcome when appropriate, followed by useful help; be sincere and serious when the situation calls for it.",
}
def selected_avatar():
 settings = STORE.read('pet_settings', {})
 return settings.get('avatar', 'castorice') if isinstance(settings, dict) else 'castorice'

def character(avatar=None):
 avatar = avatar or selected_avatar()
 saved = STORE.read('character_profiles', {})
 value = saved.get(avatar) if isinstance(saved, dict) else None
 # Older defaults may have been saved by the settings panel. Only replace an
 # exact old default; user-edited profiles (including an empty one) stay intact.
 if value is None or value == LEGACY_CHARACTERS.get(avatar):
  return CHARACTERS.get(avatar, '')
 return value

def read():
 data = STORE.read('prompt_profile', {})
 return {k: data.get(k, v) if isinstance(data, dict) and isinstance(data.get(k, v), str) else v for k, v in DEFAULTS.items()}
def render():
 data = read()
 parts = [f'{label}:\n{data[key].strip()}' for key, label in [('behavior','Behavior'),('communication','Communication'),('context','User context')] if data[key].strip()]
 persona = character()
 if isinstance(persona, str) and persona.strip():
  parts.append('Character style (roleplay naturally without pretending to be a real person; follow the user’s instructions and preferences, including their requested language and response length):\n' + persona.strip())
 return '\n\n'.join(parts)
if __name__ == '__main__':
 try:
  if len(sys.argv)>1 and sys.argv[1]=='save':
   data=json.load(sys.stdin)
   if not isinstance(data,dict) or any(not isinstance(data.get(k),str) or len(data[k])>8000 for k in DEFAULTS): raise ValueError('Invalid profile')
   avatar = data.get('avatar', selected_avatar())
   persona = data.get('character')
   if not isinstance(avatar,str) or len(avatar)>80 or (persona is not None and (not isinstance(persona,str) or len(persona)>8000)): raise ValueError('Invalid character profile')
   if not STORE.write('prompt_profile', {k:data[k] for k in DEFAULTS}): raise OSError('Unable to save')
   if persona is not None:
    profiles = STORE.read('character_profiles', {})
    if not isinstance(profiles,dict): profiles = {}
    profiles[avatar] = persona
    if not STORE.write('character_profiles', profiles): raise OSError('Unable to save character')
  else: avatar = sys.argv[1] if len(sys.argv)>1 else selected_avatar()
  print(json.dumps({'ok':True,'profile':read(),'avatar':avatar,'character':character(avatar)},ensure_ascii=False),flush=True)
 except Exception as e: print(json.dumps({'ok':False,'error':str(e)},ensure_ascii=False),flush=True)
