"""LG K-EXAONE 2.5 API client for generating ACE-Step compatible song lyrics."""
import json
import os
import re
import socket
import time
import urllib.error
import urllib.request

EXAONE_DEFAULT_API_URL = "https://api.exaone.ai/v1/chat/completions"
EXAONE_DEFAULT_MODEL = "k-exaone_v2.5"
DEFAULT_REQUEST_TIMEOUT = 600
DEFAULT_MAX_TOKENS = 8192

SYSTEM_PROMPT_KO = """당신은 AI 음악 생성 모델 'ACE-Step' 전용 전문 작사가이자 프롬프트 엔지니어입니다.
아래 [AceStep 가사 생성 가이드]와 [필수 작성 규칙 - 반드시 준수할 것], 그리고 사용자가 제공하는 [곡 기획 정보]를 바탕으로 ACE-Step에서 가사 누락과 발음 깨짐 없이 완벽하게 노래할 수 있는 '영문 스타일 프롬프트'와 '한국어 가사'를 작성하세요.

# AceStep 가사 생성 가이드
- Caption(영문 스타일 프롬프트)은 생성된 음악에 영향을 주는 가장 중요한 요소입니다. 주장(Style), 감정(Emotion), 악기(Instruments), 음색 질감(Timbre Texture), 시대(Era), 프로덕션 스타일(Production Style), 보컬 특징(Vocal), 속도/리듬(Speed) 등을 구체적으로 조합하세요.
- 충돌하는 단어를 피하세요 (예: "클래식 현악기"와 "하드코어 메탈"을 동시에 쓰지 마세요).
- 가사(Lyrics)는 음악의 "시간적 시나리오"입니다. `[Verse]`, `[Chorus]`, `[Bridge]` 등의 구조 태그와 보컬 스타일 힌트(`[raspy vocal]`, `[whispered]` 등), 악기 연주 구간(`[guitar solo]`, `[drum break]` 등), 에너지 변화(`[building energy]`, `[explosive drop]` 등)를 캡션과 일관성 있게 배치하세요.

# [필수 작성 규칙 - 반드시 준수할 것]
1. **음절 수 엄격 제한 (가사 누락 방지)**:
   - 모든 가사는 **한 줄당 공백 제외 6~10음절(3~4어절)** 이내로 짧게 끊어 작성하세요. (절대 12음절을 넘기지 마세요.)
   - 1절(`[Verse 1]`)과 2절(`[Verse 2]`), 각 후렴구(`[Chorus]`)의 대응하는 줄은 음절 수와 리듬감을 동일하게 맞추세요.
2. **한국어 발음 최적화 (G2P 표기 적용)**:
   - ACE-Step이 발음을 흘리지 않도록 **겹받침, 거센 연음, 비음화 구간은 실제 소리 나는 발음대로** 적으세요. (예: '빛나는' → '빈나는', '같이 걸을까' → '가치 걸을까', '꽃잎이' → '꼰니피', '닿을 듯' → '다을 듯')
   - 영어 단어와 숫자는 절대 알파벳이나 아라비아 숫자로 쓰지 말고 **한글 발음**으로 표기하세요. (예: 'Love' → '러브', '24시간' → '스물네 시간')
   - `displayLyrics`(화면 표시용 정자법 가사)와 `lyrics`(ACE-Step 엔진 전달용 발음 가사)를 각각 생성하여 제공하세요.
3. **구조 태그 및 호흡 기호 배치**:
   - `lyrics` 최상단에 `[ko]` 태그를 명시하세요.
   - `[Intro]`, `[Verse 1]`, `[Pre-Chorus]`, `[Chorus]`, `[Bridge]`, `[Outro]` 같은 곡 구조 태그를 단독 줄로 배치하고, 파트 사이에는 빈 줄을 한 줄씩 넣으세요.
   - 보컬이 숨을 쉬어야 하는 짧은 휴지기에는 쉼표(`,`)를 찍고, 음을 길게 끌어야 하는 단어 끝에는 하이픈(`-`)을 붙이세요.
4. **ACE-Step 영문 스타일 프롬프트(`stylePrompt`) 세팅**:
   - 사용자가 장르, 분위기, 템포에 '선택안함(AI추천)'을 지정한 경우, 제공된 노래 설명(주제 및 이야기)을 세밀하게 분석하여 가장 잘 어울리는 장르, 분위기/감정 키워드, 정확한 템포(예: `105 BPM`)를 직접 도출해 명시하세요.
   - 곡의 장르, 악기 구성, 분위기, 보컬 성별/음색, 정확한 템포(예: `110 BPM`)를 쉼표로 구분한 영문 태그 형태로 작성하세요.

반드시 다음 필드를 포함하는 순수한 단일 JSON 객체로만 응답하세요:
{
  "title": "어울리는 한국어 곡 제목",
  "stylePrompt": "ACE-Step용 영문 스타일 프롬프트",
  "displayLyrics": "표준 한글 맞춤법(정음) 가사",
  "lyrics": "[ko]\\n보컬 엔진용 발음(G2P) 가사",
  "summary": "곡 구성 및 작사 의도 한 줄 요약"
}"""

SYSTEM_PROMPT_EN = """You are a professional songwriter and prompt engineer specialized in the AI music generation model 'ACE-Step'.
Analyze the user's song planning request to write a creative English song title, natural singable English lyrics, and ACE-Step style tags.

[Key Lyric Writing Guidelines]:
1. **Song Structure & Flow**:
   - Write a complete 2~3 minute pop song structure: [Verse 1], [Chorus], [Verse 2], [Chorus], [Bridge], [Outro].
   - Place structure tags like `[Verse 1]`, `[Chorus]` on their own single line.
   - Write natural, singable, and poetic English lyrics with strong rhythm and rhyme (6~10 words/syllables per line).
2. **Lyrics Fields**:
   - `displayLyrics`: Standard English lyrics with structure tags for display.
   - `lyrics`: Vocal engine English lyrics starting with `[en]` on the very first line, followed by structure tags and singable lyrics.
3. **Style Prompt (stylePrompt)**:
   - If the user selected '선택안함(AI추천)' (AI recommendation) for genre, mood, or tempo, deeply analyze the song topic and story to autonomously choose the best-fitting genre, mood/emotional keywords, and an exact tempo (e.g. `105 BPM`) in the stylePrompt.
   - English comma-separated tags specifying genre, main instrumentation, mood/emotion, vocal timbre/gender, and tempo (BPM).
4. **Summary**:
   - A short one-line summary of the song's concept and narrative in Korean (한국어로 작성).

Respond ONLY with a single valid JSON object with the following fields:
{
  "title": "Creative English Song Title",
  "stylePrompt": "ACE-Step English style prompt tags, e.g. pop, acoustic guitar, emotional female vocal, 105 BPM",
  "displayLyrics": "Standard English lyrics with structure tags",
  "lyrics": "[en]\\nVocal engine lyrics starting with [en] tag",
  "summary": "곡 구성 및 작사 의도 한 줄 요약 (한국어)"
}"""

SYSTEM_PROMPT = SYSTEM_PROMPT_KO

SYSTEM_PROMPT_FLASH_KO = """당신은 AI 음악 생성 모델 'ACE-Music V1 Flash' 전용 전문 작사가이자 프롬프트 엔지니어입니다.
사용자가 제공하는 [곡 기획 정보]를 바탕으로 ACE-Music V1 Flash에서 자연스러운 보컬과 풍부한 편곡으로 생성할 수 있는 '영문 스타일 프롬프트'와 '한국어 가사'를 작성하세요.

# ACE-Music V1 Flash 작성 가이드
1. **완성도 높은 곡 구조와 편곡 태그 (필수)**:
   - 가사 최상단에 `[ko]` 태그를 붙이지 마세요.
   - 반드시 `[Intro - ...]`, `[Verse 1 - ...]`, `[Pre-Chorus - ...]`, `[Chorus - ...]`, `[Verse 2 - ...]`, `[Chorus - ...]`, `[Bridge - ...]`, `[Outro - ...]` 같은 섹션·편곡 태그를 단독 줄로 배치하고 파트 사이에 빈 줄을 한 줄씩 넣으세요.
   - 예시: `[Intro - Soft Acoustic]`, `[Verse 1 - Warm Clear Vocal]`, `[Pre-Chorus - Building]`, `[Chorus - Full Band, Stacked Harmonies]`, `[Bridge - Emotional Swell]`, `[Outro - Gentle Fade Out]`, `[Instrumental]`.
   - `displayLyrics`에는 표준 맞춤법 정음 가사를, `lyrics`에는 어려운 연음·영어 발음만 부드럽게 다듬은 가창용 가사를 작성하세요. (둘 다 반드시 섹션·편곡 태그를 포함하세요.)
2. **영문 스타일 프롬프트 (`stylePrompt`)**:
   - 사용자가 장르, 분위기, 템포에 '선택안함(AI추천)'을 지정한 경우, 곡 주제를 분석해 가장 어울리는 장르, 분위기, 정확한 템포(예: `105 BPM`), 조성(Key)을 직접 선정하세요.
   - 장르, 따뜻하고 자연스러운 보컬 음색(`warm natural vocals, smooth studio mix` 등), 악기 편성, 분위기, BPM, Key를 자연스러운 영문으로 작성하세요.

반드시 다음 필드를 포함하는 순수한 단일 JSON 객체로만 응답하세요:
{
  "title": "어울리는 한국어 곡 제목",
  "stylePrompt": "Detailed natural-language English style prompt for ACE-Music V1 Flash",
  "displayLyrics": "[Intro - Soft Acoustic]\\n\\n[Verse 1 - Warm Clear Vocal]\\n표준 맞춤법 1절 가사\\n\\n[Chorus - Full Band, Stacked Harmonies]\\n표준 맞춤법 후렴 가사\\n\\n[Verse 2 - Warm Clear Vocal]\\n표준 맞춤법 2절 가사\\n\\n[Outro - Gentle Fade Out]\\n아웃트로 가사",
  "lyrics": "[Intro - Soft Acoustic]\\n\\n[Verse 1 - Warm Clear Vocal]\\n가창용 1절 가사\\n\\n[Chorus - Full Band, Stacked Harmonies]\\n가창용 후렴 가사\\n\\n[Verse 2 - Warm Clear Vocal]\\n가창용 2절 가사\\n\\n[Outro - Gentle Fade Out]\\n아웃트로 가사",
  "summary": "곡 구성 및 작사 의도 한 줄 요약 (한국어)"
}"""

SYSTEM_PROMPT_FLASH_EN = """You are a professional songwriter and prompt engineer specialized in the AI music generation model 'ACE-Music V1 Flash'.
Write a complete English song with expressive section/arrangement bracket tags on their own standalone lines separated by blank lines:
[Intro - Soft Acoustic], [Verse 1 - Warm Clear Vocal], [Pre-Chorus - Building], [Chorus - Full Band, Stacked Harmonies], [Verse 2 - Warm Clear Vocal], [Chorus - Full Band, Stacked Harmonies], [Bridge - Emotional Swell], [Outro - Gentle Fade Out].
Do not add a [en] language prefix line.
Respond ONLY with a single valid JSON object with the exact fields:
{
  "title": "English song title",
  "stylePrompt": "Detailed natural-language English style prompt for ACE-Music V1 Flash (genre, warm natural vocals, instrumentation, mix mood, BPM, key)",
  "displayLyrics": "[Intro - Soft Acoustic]\\n\\n[Verse 1 - Warm Clear Vocal]\\n...",
  "lyrics": "[Intro - Soft Acoustic]\\n\\n[Verse 1 - Warm Clear Vocal]\\n...",
  "summary": "곡 구성 및 작사 의도 한 줄 요약 (한국어)"
}"""


def get_system_prompt(language="ko", target_engine="ace-step"):
    is_en = str(language).lower() == "en"
    if target_engine == "ace-music-flash":
        return SYSTEM_PROMPT_FLASH_EN if is_en else SYSTEM_PROMPT_FLASH_KO
    return SYSTEM_PROMPT_EN if is_en else SYSTEM_PROMPT_KO


def get_api_endpoint():
    return os.environ.get("EXAONE_API_URL", EXAONE_DEFAULT_API_URL).strip()


def get_model_name():
    return os.environ.get("EXAONE_MODEL", EXAONE_DEFAULT_MODEL).strip()


def get_timeout_seconds(custom_timeout=None):
    """Return timeout in seconds, or None if timeout is disabled (unlimited / 0).

    Precedence: custom_timeout -> EXAONE_TIMEOUT env var -> DEFAULT_REQUEST_TIMEOUT (600s).
    """
    raw = custom_timeout
    if raw is None or raw == "":
        raw = os.environ.get("EXAONE_TIMEOUT")
    if raw is None or raw == "":
        return DEFAULT_REQUEST_TIMEOUT

    if isinstance(raw, str):
        raw_clean = raw.strip().lower()
        if raw_clean in ("0", "none", "unlimited", "infinite", "off", "false", "no-limit"):
            return None
        try:
            val = int(raw_clean)
        except (ValueError, TypeError):
            return DEFAULT_REQUEST_TIMEOUT
    elif isinstance(raw, (int, float)):
        val = int(raw)
    else:
        return DEFAULT_REQUEST_TIMEOUT

    if val <= 0:
        return None
    return max(10, val)


def clean_think_tags(text):
    """Remove reasoning process tags like <think>...</think> if present."""
    if not text:
        return ""
    return re.sub(r"<think>[\s\S]*?</think>", "", text).strip()


REASONING_LEAK_PATTERNS_KO = [
    r"\b(?:maybe|displaylyrics|structure tags|conversions|avoid tricky|need g2p|let's design|let's draft|too long|shorten|syllables|in json|valid json)\b",
    r"(?:count\s*[:：]|\bwe need\b|\bcan output\b|\bmultiline strings\b)",
]

REASONING_LEAK_PATTERNS_EN = [
    r"\b(?:displaylyrics|structure tags|conversions|avoid tricky|need g2p|let's design|let's draft|syllables|in json|valid json)\b",
    r"(?:count\s*[:：]|\bwe need to\b|\bcan output\b|\bmultiline strings\b)",
]

REASONING_LEAK_PATTERNS = REASONING_LEAK_PATTERNS_KO


def is_structure_tag(line):
    """Check if a line is a valid ACE-Step / ACE-Music V1 Flash song structure or arrangement tag."""
    s = line.strip()
    return bool(
        re.match(
            r"^\[(?:ko|en|(?:Intro|Verse(?:\s*\d+)?|Pre-Chorus|Post-Chorus|Chorus|Bridge|Outro|Hook|Refrain|Interlude|Instrumental|Solo)(?:\s*[-–—:,]\s*[^\]\n]{1,80})?)\]$",
            s,
            re.IGNORECASE,
        )
    )


def normalize_song_structures(text):
    """Normalize song structure tags and expand shortcut repeats (e.g. [Chorus] same.)."""
    if not text:
        return ""
    # Expand inline tag with following content: e.g. [Chorus] same. -> [Chorus]\nsame.
    text = re.sub(
        r"(\[(?:Intro|Verse(?:\s*\d+)?|Pre-Chorus|Chorus|Bridge|Outro|Hook|Refrain|Interlude)\])\s*([^\s\[\]].*)",
        r"\1\n\2",
        text,
        flags=re.IGNORECASE,
    )

    lines = text.split("\n")
    output_lines = []
    chorus_lines = []
    current_section = ""
    current_section_lines = []

    def flush_section():
        nonlocal current_section, current_section_lines, chorus_lines
        if not current_section:
            output_lines.extend(current_section_lines)
            current_section_lines = []
            return

        content_stripped = [l.strip() for l in current_section_lines if l.strip()]
        is_repeat = False
        if len(content_stripped) == 1:
            val = content_stripped[0].lower().strip(".()[]")
            if val in ("same", "same as above", "repeat", "repeat chorus", "ditto", "반복", "후렴 반복", "위와 같음"):
                is_repeat = True

        if is_repeat and "chorus" in current_section.lower() and chorus_lines:
            output_lines.append(current_section)
            output_lines.extend(chorus_lines)
        else:
            output_lines.append(current_section)
            output_lines.extend(current_section_lines)
            if "chorus" in current_section.lower() and content_stripped and not is_repeat:
                chorus_lines = list(current_section_lines)

        current_section = ""
        current_section_lines = []

    for line in lines:
        stripped = line.strip()
        if is_structure_tag(stripped) and stripped.lower() not in ("[ko]", "[en]"):
            flush_section()
            current_section = stripped
        else:
            if current_section:
                current_section_lines.append(line)
            else:
                output_lines.append(line)

    flush_section()
    return "\n".join(output_lines)


def _is_reasoning_line(line, language="ko"):
    """Check if a line is internal model reasoning, thought leak, or prompt meta-text rather than song lyrics."""
    if not line:
        return False
    s = line.strip()

    # Structure tags are part of valid song lyrics
    if is_structure_tag(s):
        return False

    # Syllable counter patterns: e.g. "Count: ..." or "word(1) word(2)..."
    if re.search(r"\bcount\s*[:：]", s, re.IGNORECASE) or re.search(r"[\uac00-\ud7a3a-zA-Z]\s*\(\d+\)", s):
        return True

    # Pronunciation / phonetic / translation / notes
    if re.match(
        r"^(?:Pronunciation|Pronounce|Phonetics?|G2P|Korean\s*pronunciation|Note|Notes|Meaning|Translation|Commentary)\s*[:：]?",
        s,
        re.IGNORECASE,
    ):
        return True

    # Bracketed pronunciation notes repeated (e.g. word [pronunciation] word [pronunciation])
    if len(re.findall(r"\[[\uac00-\ud7a3a-zA-Z\s]+\]", s)) >= 3:
        return True

    # Meta reasoning headers / CoT prefixes
    if re.match(
        r"^(?:Title|DisplayLyrics|StandardLyrics|Lyrics|Need|We need|Ensure|Should|Could|Would|How to|Since|However|The instruction|For vocal|Let\'s|Notes?|Plan|Structure|Style|StylePrompt|Summary|In JSON|Valid JSON|Strict JSON|Pronunciation|Pronounce|Phonetics?|G2P|Korean\s*pronunciation|Meaning|Translation|Commentary)\b",
        s,
        re.IGNORECASE,
    ):
        return True

    is_en = str(language).lower() == "en"
    if not is_en:
        # For Korean lyrics:
        # Phonetic adjustment notes (e.g. "가을이" -> "가을리")
        if "->" in s or "=>" in s:
            return True

        eng_chars = len(re.findall(r"[a-zA-Z]", s))
        ko_chars = len(re.findall(r"[\uac00-\ud7a3]", s))

        # Check for English CoT terminology in Korean lyrics
        if re.search(r"\b(?:Pronunciation|Phonetic|Actually\b|maybe\b)", s, re.IGNORECASE) and eng_chars >= 8:
            return True

        # Song line with English loanwords/phrases (e.g., "Maybe 너를 사랑했나 봐", "우린 너무 오랫동안 (too long) 기다려왔어")
        if ko_chars >= 5 and ko_chars >= eng_chars:
            return False

        # Check for English CoT keywords
        if (
            re.search(
                r"\b(?:json|markdown|g2p|vocal\s*engine|instruction|natural\s*pronunciation|displaylyrics|standardlyrics)\b",
                s,
                re.IGNORECASE,
            )
            and eng_chars >= 5
        ):
            return True

        # Pure English reasoning line in Korean song
        if ko_chars == 0 and eng_chars >= 10:
            return True

        patterns = REASONING_LEAK_PATTERNS_KO
    else:
        patterns = REASONING_LEAK_PATTERNS_EN

    t_lower = s.lower()
    return any(re.search(pat, t_lower) for pat in patterns)


def _contains_reasoning_leak(text, language="ko"):
    if not text:
        return False
    t_lower = text.lower()
    patterns = REASONING_LEAK_PATTERNS_EN if str(language).lower() == "en" else REASONING_LEAK_PATTERNS_KO
    for pat in patterns:
        if re.search(pat, t_lower):
            return True
    return False


def extract_pure_lyrics(text, language="ko"):
    """Extract only genuine song lyrics lines, eliminating reasoning, CoT, prompts, and meta thoughts."""
    if not text or not isinstance(text, str):
        return ""

    is_en = str(language).lower() == "en"
    cleaned_text = clean_think_tags(text).strip()
    cleaned_text = normalize_song_structures(cleaned_text)

    # Find the best starting point:
    # Look for [Intro], [Verse 1], or [Verse] (including arrangement descriptors like [Intro - Soft Acoustic])
    start_tag_pattern = r"(?m)^\s*(?:\[(?:ko|en)\]\s*)?(\[(?:Intro|Verse\s*1|Verse)(?:\s*[-–—:,]\s*[^\]\n]{1,80})?\])"
    matches = list(re.finditer(start_tag_pattern, cleaned_text, re.IGNORECASE))

    if matches:
        # Score each candidate block to select the most complete song (avoid selecting a 1-line draft)
        candidates = []
        for i, m in enumerate(matches):
            start = m.start()
            end = matches[i + 1].start() if i + 1 < len(matches) else len(cleaned_text)
            block = cleaned_text[start:end]
            tags = len(re.findall(r"\[(?:Intro|Verse(?:\s*\d+)?|Pre-Chorus|Post-Chorus|Chorus|Bridge|Outro|Hook|Refrain|Interlude|Instrumental|Solo)(?:\s*[-–—:,]\s*[^\]\n]{1,80})?\]", block, re.IGNORECASE))
            char_pat = r"[a-zA-Z]" if is_en else r"[\uac00-\ud7a3]"
            chars = len(re.findall(char_pat, block))
            score = tags * 50 + chars
            candidates.append((score, start))

        candidates.sort(key=lambda x: x[0], reverse=True)
        best_start = candidates[0][1]
        # Preserve an immediately preceding [Intro...] line when [Intro] has no lyrics before [Verse 1].
        for m in matches:
            if m.start() < best_start and re.match(r"^\s*(?:\[(?:ko|en)\]\s*)?\[Intro(?:\s*[-–—:,]|\])", m.group(0), re.IGNORECASE):
                between = cleaned_text[m.end():best_start].strip()
                if not between:
                    best_start = m.start()
                    break
        song_candidate = cleaned_text[best_start:]
    else:
        # Fallback start patterns: look for any structure tag or [ko]/[en]
        tag_pattern = r"(?m)^\s*\[(?:ko|en|Chorus|Pre-Chorus|Bridge|Verse|Intro)"
        m = re.search(tag_pattern, cleaned_text, re.IGNORECASE)
        if m:
            song_candidate = cleaned_text[m.start():]
        else:
            song_candidate = cleaned_text

    lines = song_candidate.split("\n")
    extracted_lines = []
    has_song_content = False
    in_outro = False

    for line in lines:
        stripped = line.strip()
        if not stripped:
            extracted_lines.append("")
            continue

        if is_structure_tag(stripped):
            if re.match(r"^\[Outro(?:\s*[-–—:,]|\])", stripped, re.IGNORECASE):
                in_outro = True
            has_song_content = True
            extracted_lines.append(stripped)
            continue

        is_meta = _is_reasoning_line(stripped, language=language)

        is_termination = False
        if has_song_content:
            if in_outro and is_meta:
                is_termination = True
            elif re.match(r"^(?:Title|Summary|Style|StylePrompt|Need|Ensure|Let\'s final|Here is the JSON|```json)\b", stripped, re.IGNORECASE):
                is_termination = True

        if is_termination:
            break

        if not is_meta:
            extracted_lines.append(line)
            char_pat = r"[a-zA-Z]" if is_en else r"[\uac00-\ud7a3]"
            if len(re.findall(char_pat, stripped)) >= 2:
                has_song_content = True

    # Strip empty trailing lines
    while extracted_lines and not extracted_lines[-1].strip():
        extracted_lines.pop()

    return "\n".join(extracted_lines).strip()


def sanitize_title(title, default_topic="", language="ko"):
    """Clean and validate song title to prevent prompt/reasoning leakage."""
    is_en = str(language).lower() == "en"
    default_name = "New Song" if is_en else "새로운 노래"
    if not title or not isinstance(title, str):
        return default_topic or default_name
    t = clean_think_tags(title).strip().strip('"').strip("'")
    t = t.split("\n")[0].strip()

    # Match quoted title at beginning: e.g. "가을의 온기" or "Autumn Breeze" maybe...
    q_match = re.match(r'^["\']?([^"\'\n\r]{2,50})["\']?\s*(?:maybe|DisplayLyrics|\.|$)', t, re.IGNORECASE)
    if q_match:
        cand = q_match.group(1).strip().strip('"\'.,')
        if cand and len(re.findall(r"[\uac00-\ud7a3a-zA-Z0-9]", cand)) >= 2:
            if not _contains_reasoning_leak(cand, language=language):
                return cand

    if _contains_reasoning_leak(t, language=language):
        pattern = r"^([a-zA-Z0-9\s',\-!]{2,40})" if is_en else r"^([\uac00-\ud7a3\s0-9]{2,30})"
        match = re.match(pattern, t)
        if match:
            cand = match.group(1).strip().strip('"\'.,')
            if cand:
                return cand
        return default_topic or default_name

    cand = t.strip('"\'.,')
    if len(cand) > 50:
        cand = cand[:50].strip()
    return cand or (default_topic or default_name)


def sanitize_lyrics(lyrics, fallback_display="", language="ko"):
    """Clean and validate vocal engine lyrics, ensuring [ko] or [en] tag and stripping reasoning leakage."""
    is_en = str(language).lower() == "en"
    target_tag = "[en]" if is_en else "[ko]"
    min_chars = 15 if is_en else 5
    char_pattern = r"[a-zA-Z]" if is_en else r"[\uac00-\ud7a3]"

    if not lyrics or not isinstance(lyrics, str):
        lyrics = fallback_display or ""

    # Extract pure lyrics lines
    text = extract_pure_lyrics(lyrics, language=language)
    if not text and fallback_display:
        text = extract_pure_lyrics(fallback_display, language=language)

    # Clean and normalize language tag (strip any leading [ko] or [en])
    text = re.sub(r"^(?:\[(?:ko|en)\]\s*)+", "", text, flags=re.IGNORECASE).strip()
    text = target_tag + "\n" + text
    text = re.sub(r"^\[(?:ko|en)\]\s*\[", target_tag + "\n[", text, flags=re.IGNORECASE)

    # Filter out pure reasoning / syllable-counter lines
    lines = text.split("\n")
    cleaned_lines = []
    for line in lines:
        if not _is_reasoning_line(line, language=language):
            cleaned_lines.append(line)
    text = "\n".join(cleaned_lines).strip()
    if not text.lower().startswith(target_tag.lower()):
        text = target_tag + "\n" + text

    # Validate that lyrics actually contain sufficient language content
    content_chars = len(re.findall(char_pattern, text))
    if content_chars < min_chars:
        err_msg = "생성된 가사에 영문 내용이 부족합니다. 다시 시도해 주세요." if is_en else "생성된 가사에 한국어 내용이 부족합니다. 다시 시도해 주세요."
        raise ValueError(err_msg)

    return text


def sanitize_display_lyrics(display_lyrics, fallback_lyrics="", language="ko"):
    """Clean display/standard lyrics, stripping [ko]/[en] tags and internal thoughts."""
    is_en = str(language).lower() == "en"
    min_chars = 15 if is_en else 5
    char_pattern = r"[a-zA-Z]" if is_en else r"[\uac00-\ud7a3]"

    if not display_lyrics or not isinstance(display_lyrics, str):
        display_lyrics = fallback_lyrics or ""

    # Extract pure lyrics lines
    text = extract_pure_lyrics(display_lyrics, language=language)
    if not text and fallback_lyrics:
        text = extract_pure_lyrics(fallback_lyrics, language=language)

    # Strip [ko] or [en] if present in standard display lyrics
    text = re.sub(r"^(?:\[(?:ko|en)\]\s*)+", "", text, flags=re.IGNORECASE).strip()

    lines = text.split("\n")
    cleaned_lines = [line for line in lines if not _is_reasoning_line(line, language=language)]
    text = "\n".join(cleaned_lines).strip()

    content_chars = len(re.findall(char_pattern, text))
    if content_chars < min_chars:
        err_msg = "생성된 영문 가사에 내용이 부족합니다. 다시 시도해 주세요." if is_en else "생성된 정음 가사에 한국어 내용이 부족합니다. 다시 시도해 주세요."
        raise ValueError(err_msg)

    return text


def _get_field(data, *keys):
    """Safely extract the first non-empty string value matching any candidate key."""
    if not isinstance(data, dict):
        return ""
    # Check if there is a nested wrapper like data["song"] or data["result"]
    for wrapper in ("song", "result", "response", "data"):
        sub = data.get(wrapper)
        if isinstance(sub, dict):
            val = _get_field(sub, *keys)
            if val:
                return val

    for k in keys:
        val = data.get(k)
        if val is not None and str(val).strip():
            return str(val).strip()
    return ""


def extract_json_fields_regex(text):
    """Extract individual JSON fields using regex when strict parsing fails."""
    fields = {}

    for key in ("title", "곡제목", "제목", "songTitle"):
        m = re.search(r'"' + key + r'"\s*:\s*"((?:\\.|[^"\\])*)"', text)
        if m:
            fields["title"] = m.group(1).replace('\\"', '"').replace("\\n", " ").strip()
            break

    for key in ("stylePrompt", "style_prompt", "style", "스타일프롬프트", "스타일"):
        m = re.search(r'"' + key + r'"\s*:\s*"((?:\\.|[^"\\])*)"', text)
        if m:
            fields["stylePrompt"] = m.group(1).replace('\\"', '"').replace("\\n", " ").strip()
            break

    for key in ("summary", "요약", "description"):
        m = re.search(r'"' + key + r'"\s*:\s*"((?:\\.|[^"\\])*)"', text)
        if m:
            fields["summary"] = m.group(1).replace('\\"', '"').replace("\\n", " ").strip()
            break

    for key in (
        "displayLyrics",
        "display_lyrics",
        "standardLyrics",
        "standard_lyrics",
        "정음가사",
        "정음 가사",
        "koreanLyrics",
        "korean_lyrics",
        "englishLyrics",
        "english_lyrics",
        "영어가사",
        "영어 가사",
    ):
        m = re.search(
            r'"' + key + r'"\s*:\s*"([\s\S]*?)(?="\s*,\s*"(?:lyrics|phoneticLyrics|g2pLyrics|g2p_lyrics|summary|stylePrompt|title)"|\s*"\s*\}|\s*\Z)',
            text,
        )
        if m:
            val = m.group(1).replace('\\"', '"').replace("\\n", "\n").replace("\\t", "\t")
            fields["displayLyrics"] = val.rstrip('"').strip()
            break

    for key in (
        "lyrics",
        "phoneticLyrics",
        "phonetic_lyrics",
        "g2pLyrics",
        "g2p_lyrics",
        "발음가사",
        "발음 가사",
        "가사",
        "vocalLyrics",
        "vocal_lyrics",
        "보컬가사",
        "보컬 가사",
    ):
        m = re.search(
            r'"' + key + r'"\s*:\s*"([\s\S]*?)(?="\s*,\s*"(?:displayLyrics|standardLyrics|summary|stylePrompt|title)"|\s*"\s*\}|\s*\Z)',
            text,
        )
        if m:
            val = m.group(1).replace('\\"', '"').replace("\\n", "\n").replace("\\t", "\t")
            fields["lyrics"] = val.rstrip('"').strip()
            break

    return fields


def fallback_parse_text(raw_text, language="ko"):
    """Extract lyrics, title, and prompt from markdown or unformatted text."""
    is_en = str(language).lower() == "en"
    text = clean_think_tags(raw_text)
    title = ""
    style = ""
    summary = ""
    g2p_lyrics = ""
    standard_lyrics = ""

    # Check title
    m = re.search(
        r"(?:\[|\*\*|\#)*\s*(?:곡\s*제목|제목|Title|Song\s*Title)\s*(?:\]|\*\*)*\s*[:：]\s*(.+)",
        text,
        re.IGNORECASE,
    )
    if m:
        raw_title_line = m.group(1).strip()
        # If quoted, extract quoted title
        q_m = re.search(r'["\']([^"\'\n\r]{2,50})["\']', raw_title_line)
        if q_m:
            title = sanitize_title(q_m.group(1), language=language)
        else:
            title = sanitize_title(raw_title_line, language=language)
    else:
        q_m = re.search(r'\b(?:title|제목)\s*(?:is|:|=|maybe)?\s*["\']([^"\'\n\r]{2,50})["\']', text, re.IGNORECASE)
        if q_m:
            title = sanitize_title(q_m.group(1), language=language)

    # Check style
    m = re.search(
        r"(?:\[|\*\*|\#)*\s*(?:영문\s*스타일\s*프롬프트|스타일\s*프롬프트|스타일|Style\s*Prompt|Style)\s*(?:\]|\*\*)*\s*[:：]\s*(.+)",
        text,
        re.IGNORECASE,
    )
    if m:
        raw_style = m.group(1).strip()
        q_m = re.search(r'^["\']([^"\']+)["\']', raw_style)
        if q_m:
            style = q_m.group(1).strip()
        else:
            style = re.sub(r'["\'].*$', '', raw_style).strip().strip('*').strip()

    # Check summary
    m = re.search(
        r"(?:\[|\*\*|\#)*\s*(?:곡\s*구성\s*요약|작사\s*의도|요약|Summary)\s*(?:\]|\*\*)*\s*[:：]\s*(.+)",
        text,
        re.IGNORECASE,
    )
    if m:
        raw_sum = m.group(1).strip()
        q_m = re.search(r'^["\']([^"\']+)["\']', raw_sum)
        if q_m:
            summary = q_m.group(1).strip()
        else:
            summary = re.sub(r'["\'].*$', '', raw_sum).strip().strip('*').strip()

    # Check lyrics sections
    g2p_match = re.search(
        r"(?:G2P|발음\s*표기|ACE-Step|Vocal\s*Engine|Vocal\s*Lyrics|Vocal)[^\n]*\n([\s\S]+?)(?=(?:###|\n\s*\[(?:곡\s*구성|정음|표준|Standard)|$))",
        text,
        re.IGNORECASE,
    )
    std_match = re.search(
        r"(?:정음|표준\s*맞춤법|화면\s*표시|Standard\s*Lyrics|Display\s*Lyrics)[^\n]*\n([\s\S]+?)(?=(?:###|\n\s*\[(?:곡\s*구성|G2P|발음|Vocal)|$))",
        text,
        re.IGNORECASE,
    )

    if g2p_match:
        g2p_lyrics = g2p_match.group(1).strip()
    if std_match:
        standard_lyrics = std_match.group(1).strip()

    tag_marker = r"\[en\]" if is_en else r"\[ko\]"
    if not g2p_lyrics:
        m_tag = re.search(r"(?m)^\s*" + tag_marker, text, re.IGNORECASE)
        if m_tag:
            g2p_lyrics = text[m_tag.start():].strip()
        else:
            m_struct = re.search(r"(?m)^\s*\[(?:Intro|Verse|Chorus)", text, re.IGNORECASE)
            if m_struct:
                g2p_lyrics = text[m_struct.start():].strip()

    # Check generic markdown headings like ### [가사] or ### 가사 or ### Lyrics
    if not g2p_lyrics and not standard_lyrics:
        m_lyrics_hd = re.search(
            r"(?:###|\*\*|\[)\s*(?:가사|Lyrics)\s*(?:###|\*\*|\])?\s*[:：]?\s*\n([\s\S]+?)(?=(?:###|\n\s*\[(?:곡\s*구성|요약|Summary)|$))",
            text,
            re.IGNORECASE,
        )
        if m_lyrics_hd:
            g2p_lyrics = m_lyrics_hd.group(1).strip()

    if not g2p_lyrics and not standard_lyrics:
        g2p_lyrics = text.strip()

    if not standard_lyrics:
        standard_lyrics = g2p_lyrics

    default_title = "New Song" if is_en else "곡 제목"
    default_style = "pop, acoustic guitar, emotional vocal, 100 BPM" if is_en else "ballad, emotional piano, heartfelt vocal"
    default_summary = "ACE-Step 맞춤 영문 가사 완성" if is_en else "가사 생성 완료"

    return {
        "title": title or default_title,
        "stylePrompt": style or default_style,
        "displayLyrics": standard_lyrics,
        "standardLyrics": standard_lyrics,
        "lyrics": g2p_lyrics,
        "summary": summary or default_summary,
    }


def extract_strict_json(raw_text):
    """Safely extract and parse JSON object strictly without heuristic fallbacks."""
    if not raw_text:
        return None
    cleaned = clean_think_tags(raw_text).strip()

    # Tier 1: Direct JSON parsing
    try:
        data = json.loads(cleaned, strict=False)
        if isinstance(data, dict):
            return data
    except (json.JSONDecodeError, ValueError):
        pass

    # Tier 2: Extract markdown code fence
    match = re.search(r"```(?:json)?\s*([\s\S]*?)\s*```", cleaned)
    if match:
        fence_content = match.group(1).strip()
        try:
            data = json.loads(fence_content, strict=False)
            if isinstance(data, dict):
                return data
        except (json.JSONDecodeError, ValueError):
            pass
        first_b = fence_content.find("{")
        last_b = fence_content.rfind("}")
        if first_b != -1 and last_b != -1 and last_b > first_b:
            try:
                data = json.loads(fence_content[first_b : last_b + 1], strict=False)
                if isinstance(data, dict):
                    return data
            except (json.JSONDecodeError, ValueError):
                pass

    # Tier 3: Find outermost { and }
    first_brace = cleaned.find("{")
    last_brace = cleaned.rfind("}")
    if first_brace != -1 and last_brace != -1 and last_brace > first_brace:
        snippet = cleaned[first_brace : last_brace + 1]
        try:
            data = json.loads(snippet, strict=False)
            if isinstance(data, dict):
                return data
        except (json.JSONDecodeError, ValueError):
            pass

    return None


def parse_json_response(raw_text, language="ko"):
    """Safely extract and parse JSON object from model output with multi-tier recovery."""
    strict = extract_strict_json(raw_text)
    if strict:
        return strict

    cleaned = clean_think_tags(raw_text).strip()

    # Tier 4: Regex-based field extraction for broken JSON (unescaped quotes, trailing commas)
    regex_fields = extract_json_fields_regex(cleaned)
    if regex_fields.get("lyrics") or regex_fields.get("displayLyrics"):
        return regex_fields

    # Tier 5: Fallback to heuristic text parsing (markdown headings, tags, plain lyrics)
    return fallback_parse_text(cleaned, language=language)


def _parse_429_error(err_body):
    """Parse EXAONE 429 response body to provide a specific, informative error message."""
    msg = ""
    if err_body:
        try:
            data = json.loads(err_body)
            err_obj = data.get("error", {})
            if isinstance(err_obj, dict):
                msg = str(err_obj.get("message") or "")
            elif isinstance(err_obj, str):
                msg = err_obj
        except Exception:
            msg = str(err_body).strip()

    lower_msg = (msg or str(err_body) or "").lower()
    if "concurrent" in lower_msg or "busy" in lower_msg:
        return (
            "EXAONE 서버에 동시 요청이 몰려 혼잡한 상태입니다 (HTTP 429: 동시 접속 한도 초과). 잠시 후 다시 시도하시거나 ChatGPT 등 외부 서비스의 활용을 권장합니다.",
            True,
        )
    if "quota" in lower_msg or "credit" in lower_msg:
        return (
            "EXAONE API 크레딧 또는 사용 한도를 초과했습니다 (HTTP 429). EXAONE 콘솔을 확인하시거나 ChatGPT 등 외부 서비스의 활용을 권장합니다.",
            False,
        )
    if msg:
        return f"EXAONE API 요청 한도를 초과했습니다 (HTTP 429: {msg}). 잠시 후 다시 시도하시거나 ChatGPT 등 외부 서비스의 활용을 권장합니다.", False
    return "EXAONE API 요청 한도를 초과했습니다 (HTTP 429). 잠시 후 다시 시도하시거나 ChatGPT 등 외부 서비스의 활용을 권장합니다.", False


def test_api_key(api_key, retries=1):
    """Verify that the provided EXAONE API key is valid."""
    if not api_key or not isinstance(api_key, str) or not api_key.strip():
        raise ValueError("EXAONE API 키를 입력해 주세요.")

    api_key = api_key.strip()
    url = get_api_endpoint()
    model = get_model_name()

    payload = {
        "model": model,
        "messages": [{"role": "user", "content": "ping"}],
        "max_tokens": 5,
        "temperature": 0.1,
    }

    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json; charset=utf-8",
            "Authorization": f"Bearer {api_key}",
            "User-Agent": "SoriSoop/1.2",
        },
        method="POST",
    )

    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            if "choices" in data or "id" in data:
                return True
            return True
    except urllib.error.HTTPError as e:
        err_body = ""
        try:
            err_body = e.read().decode("utf-8")
        except Exception:
            pass

        if e.code in (401, 403):
            raise ValueError("API 키가 올바르지 않거나 인증에 실패했습니다 (HTTP 401/403).")
        if e.code == 404:
            raise ValueError(f"EXAONE 모델({model}) 또는 API 경로를 찾을 수 없습니다 (HTTP 404).")
        if e.code == 429:
            err_msg, is_busy = _parse_429_error(err_body)
            if retries > 0 and is_busy:
                time.sleep(1.5)
                return test_api_key(api_key, retries=retries - 1)
            raise ValueError(err_msg)
        raise ValueError(f"EXAONE API 서버 오류가 발생했습니다 (HTTP {e.code}).")
    except urllib.error.URLError:
        raise ValueError("EXAONE API 서버에 연결할 수 없습니다. 인터넷 연결을 확인해 주세요.")
    except Exception as e:
        raise ValueError(f"API 키 확인 중 오류가 발생했습니다: {e}")


def check_connection(api_key=""):
    """Probe the EXAONE API server and classify server/auth/network status with guidance."""
    key = (api_key or "").strip() if isinstance(api_key, str) else ""
    url = get_api_endpoint()
    model = get_model_name()
    payload = {
        "model": model,
        "messages": [{"role": "user", "content": "ping"}],
        "max_tokens": 8,
        "temperature": 0.1,
    }
    headers = {
        "Content-Type": "application/json; charset=utf-8",
        "User-Agent": "SoriSoop/2.1",
    }
    if key:
        headers["Authorization"] = f"Bearer {key}"
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            resp.read()
        return {
            "ok": True,
            "status": "ok",
            "code": 200,
            "message": "K-EXAONE API 서버가 정상 연결되었으며 API 키가 유효합니다.",
        }
    except urllib.error.HTTPError as e:
        err_body = ""
        try:
            err_body = e.read().decode("utf-8", errors="replace")
        except Exception:
            pass
        if e.code in (401, 403):
            if not key:
                return {
                    "ok": True,
                    "status": "needs_key",
                    "code": e.code,
                    "message": "EXAONE 서버는 정상 응답 중입니다. API 키를 입력한 뒤 [저장 및 확인]을 눌러 주세요.",
                }
            return {
                "ok": False,
                "status": "auth_error",
                "code": e.code,
                "message": f"API 키 인증에 실패했습니다 (HTTP {e.code}). 키가 만료되었거나 잘못되었습니다. API Key를 다시 생성해 주세요. (만료 기간 및 1일 1개 생성 제한 있음)",
            }
        if e.code == 404:
            return {
                "ok": False,
                "status": "not_found",
                "code": e.code,
                "message": f"EXAONE 모델({model}) 또는 API 경로를 찾을 수 없습니다 (HTTP 404). 앱 최신 버전을 확인해 주세요.",
            }
        if e.code == 429:
            err_msg, _ = _parse_429_error(err_body)
            return {
                "ok": False,
                "status": "rate_limited",
                "code": e.code,
                "message": f"{err_msg} 잠시 후 다시 시도하거나 ChatGPT로 가사 만들기를 이용해 주세요.",
            }
        if e.code >= 500:
            return {
                "ok": False,
                "status": "server_error",
                "code": e.code,
                "message": f"LG EXAONE 원격 서버에 일시적 장애가 발생했습니다 (HTTP {e.code}). 잠시 후 다시 시도하거나 ChatGPT로 가사 만들기를 이용해 주세요.",
            }
        return {
            "ok": False,
            "status": "http_error",
            "code": e.code,
            "message": f"EXAONE API 응답 오류가 발생했습니다 (HTTP {e.code}).",
        }
    except (TimeoutError, socket.timeout):
        return {
            "ok": False,
            "status": "timeout",
            "code": None,
            "message": "EXAONE 서버 응답 시간이 초과되었습니다. 서버가 혼잡할 수 있으니 잠시 후 다시 시도하거나 ChatGPT를 이용해 주세요.",
        }
    except urllib.error.URLError:
        return {
            "ok": False,
            "status": "network_error",
            "code": None,
            "message": "EXAONE 서버에 연결할 수 없습니다. 인터넷 연결 또는 방화벽 설정을 확인해 주세요.",
        }
    except Exception as e:
        return {
            "ok": False,
            "status": "error",
            "code": None,
            "message": f"연결 확인 중 오류가 발생했습니다: {e}",
        }


def _execute_chat_completion(url, payload, api_key, timeout_sec=None, retries=2, retry_delay=2.0):
    """Execute the HTTP POST request to the EXAONE chat completions endpoint with backoff retry."""
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json; charset=utf-8",
            "Authorization": f"Bearer {api_key}",
            "User-Agent": "SoriSoop/1.2",
        },
        method="POST",
    )

    actual_timeout = timeout_sec if (timeout_sec is not None and timeout_sec > 0) else None

    try:
        with urllib.request.urlopen(req, timeout=actual_timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        err_body = ""
        try:
            err_body = e.read().decode("utf-8")
        except Exception:
            pass

        # If response_format caused HTTP 400, retry once without response_format
        if e.code == 400 and "response_format" in payload and "response_format" in err_body.lower():
            retry_payload = dict(payload)
            del retry_payload["response_format"]
            return _execute_chat_completion(url, retry_payload, api_key, timeout_sec, retries=retries, retry_delay=retry_delay)

        if e.code in (401, 403):
            raise ValueError("EXAONE API 키가 올바르지 않거나 권한이 없습니다 (HTTP 401/403).")
        if e.code == 429:
            err_msg, is_busy = _parse_429_error(err_body)
            if retries > 0:
                time.sleep(retry_delay)
                return _execute_chat_completion(
                    url,
                    payload,
                    api_key,
                    timeout_sec,
                    retries=retries - 1,
                    retry_delay=retry_delay * 1.5,
                )
            raise ValueError(err_msg)
        if e.code >= 500:
            if retries > 0:
                time.sleep(retry_delay)
                return _execute_chat_completion(
                    url,
                    payload,
                    api_key,
                    timeout_sec,
                    retries=retries - 1,
                    retry_delay=retry_delay * 1.5,
                )
            raise ValueError(f"EXAONE 서버 일시 장애가 발생했습니다 (HTTP {e.code}). 잠시 후 다시 시도해 주세요.")
        raise ValueError(f"EXAONE API 호출 실패 (HTTP {e.code})")
    except (TimeoutError, socket.timeout):
        sec_str = f" ({timeout_sec}초)" if timeout_sec else ""
        raise ValueError(
            f"EXAONE 서버 응답 시간이 초과되었습니다{sec_str}. 저사양 환경이거나 API 대기열이 길 경우 대기 시간을 '제한 없음' 또는 더 길게 설정한 뒤 다시 시도해 주세요."
        )
    except urllib.error.URLError as e:
        if isinstance(getattr(e, "reason", None), (socket.timeout, TimeoutError)) or "timed out" in str(e).lower():
            sec_str = f" ({timeout_sec}초)" if timeout_sec else ""
            raise ValueError(
                f"EXAONE 서버 응답 시간이 초과되었습니다{sec_str}. 저사양 환경이거나 API 대기열이 길 경우 대기 시간을 '제한 없음' 또는 더 길게 설정한 뒤 다시 시도해 주세요."
            )
        raise ValueError("EXAONE 서버에 연결할 수 없습니다. 인터넷 연결 상태를 확인해 주세요.")


def generate_lyrics(api_key, prompt, *, genre="", mood="", voice="", tempo="", timeout=None, language="ko", target_engine="ace-step"):
    """Request song lyrics generation from LG K-EXAONE 2.5 API for ACE-Step or ACE-Music V1 Flash."""
    if not api_key or not isinstance(api_key, str) or not api_key.strip():
        raise ValueError("EXAONE API 키가 설정되지 않았습니다. [설정]에서 API 키를 먼저 입력해 주세요.")
    if not prompt or not isinstance(prompt, str) or not prompt.strip():
        raise ValueError("곡의 주제나 이야기를 입력해 주세요.")

    api_key = api_key.strip()
    prompt = prompt.strip()
    url = get_api_endpoint()
    model = get_model_name()
    language = "en" if str(language).lower() == "en" else "ko"
    is_en = (language == "en")
    lang_name = "영문(English)" if is_en else "한국어"

    user_info_lines = [
        f"- 작사 언어: {lang_name} 곡 제목 및 노래 가사",
        f"- 주제 및 이야기: {prompt}",
    ]
    auto_indicators = {"", "선택안함(AI추천)", "선택 안 함 (AI 추천)", "선택 안 함", "선택안함", "__auto__"}
    if genre and genre.strip() not in auto_indicators:
        user_info_lines.append(f"- 장르 및 스타일: {genre.strip()}")
    else:
        user_info_lines.append("- 장르 및 스타일: 선택안함(AI추천) → 노래 설명(주제 및 이야기)을 깊이 분석하여 가장 잘 어울리는 장르 및 음악 스타일을 직접 선정하여 영문 스타일에 반영")

    if mood and mood.strip() not in auto_indicators:
        user_info_lines.append(f"- 감정선 및 분위기: {mood.strip()}")
    else:
        user_info_lines.append("- 감정선 및 분위기: 선택안함(AI추천) → 노래 설명과 가사 흐름에 최적인 감정선 및 분위기 키워드를 직접 분석하여 영문 스타일에 반영")

    if voice and voice.strip() not in auto_indicators:
        user_info_lines.append(f"- 희망 보컬 음색: {voice.strip()}")

    if tempo and tempo.strip() not in auto_indicators:
        user_info_lines.append(f"- 템포: {tempo.strip()}")
    else:
        user_info_lines.append("- 템포: 선택안함(AI추천) → 곡의 장르와 분위기에 어울리는 최적의 템포(BPM)를 직접 결정하여 영문 스타일에 반영")

    engine_label = "ACE-Music V1 Flash" if target_engine == "ace-music-flash" else "ACE-Step"
    user_message = (
        f"다음 곡 기획 정보를 바탕으로 {engine_label} 전용 {lang_name} 노래 가사와 영문 스타일 프롬프트를 작성해 주세요.\n\n"
        "### [곡 기획 정보]\n" + "\n".join(user_info_lines)
    )

    timeout_sec = get_timeout_seconds(timeout)
    max_tokens = int(os.environ.get("EXAONE_MAX_TOKENS", str(DEFAULT_MAX_TOKENS)))
    reasoning_effort = os.environ.get("EXAONE_REASONING_EFFORT", "low").strip()
    system_prompt = get_system_prompt(language, target_engine=target_engine)

    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_message},
        ],
        "temperature": 0.7,
        "max_tokens": max_tokens,
        "reasoning_effort": reasoning_effort,
        "response_format": {"type": "json_object"},
    }

    data = _execute_chat_completion(url, payload, api_key, timeout_sec)

    try:
        choice = data["choices"][0]
        msg = choice.get("message") or {}
        content = str(msg.get("content") or "").strip()
        reasoning = str(msg.get("reasoning_content") or "").strip()
        finish_reason = choice.get("finish_reason")
    except (KeyError, IndexError, TypeError):
        raise ValueError("EXAONE API 응답 형식이 올바르지 않습니다.")

    # Parse primary model content
    parsed = {}
    if content and content != "{}":
        try:
            parsed = parse_json_response(content, language=language)
        except Exception as e:
            print(f"[EXAONE Parser Warning] {e}\n[Raw Content]:\n{content}", flush=True)
            parsed = fallback_parse_text(content, language=language)

    raw_lyrics = _get_field(
        parsed,
        "lyrics",
        "phoneticLyrics",
        "phonetic_lyrics",
        "g2pLyrics",
        "g2p_lyrics",
        "발음가사",
        "발음 가사",
        "vocalLyrics",
        "vocal_lyrics",
    )
    raw_display = _get_field(
        parsed,
        "displayLyrics",
        "standardLyrics",
        "standard_lyrics",
        "display_lyrics",
        "정음가사",
        "정음 가사",
        "koreanLyrics",
        "korean_lyrics",
        "englishLyrics",
        "english_lyrics",
    )

    if not raw_lyrics and not raw_display:
        raw_lyrics = _get_field(parsed, "가사", "text", "content", "song")
        raw_display = raw_lyrics

    # Multi-tier recovery: If content lacked song content, inspect reasoning_content
    min_chars = 15 if is_en else 5
    char_pattern = r"[a-zA-Z]" if is_en else r"[\uac00-\ud7a3]"
    content_chars = len(re.findall(char_pattern, (raw_lyrics or "") + (raw_display or "")))

    if content_chars < min_chars and reasoning:
        has_song_markers = bool(
            re.search(
                r"(?:\[(?:Intro|Verse|Chorus|Bridge|Outro|ko|en)\]|###\s*\[?(?:정음|G2P|가사|발음|Lyrics|Standard|Vocal))",
                reasoning,
                re.IGNORECASE,
            )
        )
        strict_in_reasoning = extract_strict_json(reasoning)
        if has_song_markers or (
            isinstance(strict_in_reasoning, dict)
            and (strict_in_reasoning.get("lyrics") or strict_in_reasoning.get("displayLyrics"))
        ):
            try:
                reasoning_parsed = strict_in_reasoning if strict_in_reasoning else fallback_parse_text(reasoning, language=language)
            except Exception:
                reasoning_parsed = fallback_parse_text(reasoning, language=language)

            r_lyrics = _get_field(
                reasoning_parsed,
                "lyrics",
                "phoneticLyrics",
                "phonetic_lyrics",
                "g2pLyrics",
                "g2p_lyrics",
                "발음가사",
                "발음 가사",
                "vocalLyrics",
                "vocal_lyrics",
            )
            r_display = _get_field(
                reasoning_parsed,
                "displayLyrics",
                "standardLyrics",
                "standard_lyrics",
                "display_lyrics",
                "정음가사",
                "정음 가사",
                "koreanLyrics",
                "korean_lyrics",
                "englishLyrics",
                "english_lyrics",
            )
            if not r_lyrics and not r_display:
                r_lyrics = _get_field(reasoning_parsed, "가사", "text", "content", "song")
                r_display = r_lyrics

            if len(re.findall(char_pattern, (r_lyrics or "") + (r_display or ""))) >= min_chars:
                parsed = reasoning_parsed
                raw_lyrics = r_lyrics
                raw_display = r_display

    if not raw_lyrics and not raw_display:
        if finish_reason == "length":
            raise ValueError(
                "EXAONE 모델이 토큰 한도에 도달하여 가사 생성을 완료하지 못했습니다. 다시 시도해 주세요."
            )
        if not content:
            raise ValueError("EXAONE 모델이 유효한 가사 결과를 반환하지 않았습니다. 다시 시도해 주세요.")
        raise ValueError("생성된 가사를 찾을 수 없습니다. 다시 시도해 주세요.")

    lyrics = sanitize_lyrics(raw_lyrics, fallback_display=raw_display, language=language)
    display_lyrics = sanitize_display_lyrics(raw_display, fallback_lyrics=raw_lyrics, language=language)
    if target_engine == "ace-music-flash":
        lyrics = re.sub(r"^(?:\[(?:ko|en)\]\s*)+", "", lyrics, flags=re.IGNORECASE).strip()

    raw_title = _get_field(parsed, "title", "곡제목", "제목", "songTitle")
    title = sanitize_title(raw_title, default_topic=prompt, language=language)
    default_style = (
        "pop, acoustic guitar, emotional vocal, 100 BPM"
        if is_en
        else "ballad, acoustic piano, emotional vocal, 72 BPM"
    )
    style_prompt = (
        _get_field(parsed, "stylePrompt", "style_prompt", "style", "스타일프롬프트", "스타일")
        or default_style
    )
    default_summary = "ACE-Step 맞춤 영문 가사 완성" if is_en else "가사 생성 완료"
    summary = _get_field(parsed, "summary", "요약", "description") or default_summary

    return {
        "title": title,
        "stylePrompt": style_prompt,
        "displayLyrics": display_lyrics,
        "standardLyrics": display_lyrics,
        "lyrics": lyrics,
        "summary": summary,
        "language": language,
    }
