import speech_recognition as sr
from pydub import AudioSegment
import os
import sys
from dotenv import load_dotenv

# --- FFmpeg 및 FFprobe 실행 파일 경로 설정 ---
# 스크립트가 실행되는 디렉토리를 기준으로 ffmpeg/bin 폴더의 절대 경로를 계산합니다.
script_dir = os.path.dirname(os.path.abspath(__file__))
ffmpeg_bin_dir = os.path.join(script_dir, "ffmpeg", "bin")

# ffmpeg/bin 디렉토리를 현재 프로세스의 환경 변수 PATH에 추가합니다.
# 이것이 pydub이 ffmpeg 실행 파일을 찾는 가장 확실한 방법입니다.
os.environ["PATH"] += os.pathsep + ffmpeg_bin_dir

# pydub이 ffmpeg/ffprobe를 자동으로 찾도록 설정합니다.
# 위에서 PATH를 설정했기 때문에, pydub은 이제 ffmpeg과 ffprobe를 찾을 수 있어야 합니다.
# 하지만 만약을 위해 명시적으로 경로를 설정해주는 것이 더 안정적일 수 있습니다.
try:
    AudioSegment.converter = os.path.join(ffmpeg_bin_dir, "ffmpeg.exe")
    AudioSegment.ffprobe = os.path.join(ffmpeg_bin_dir, "ffprobe.exe")
    print(f"✅ FFmpeg 실행 경로가 '{AudioSegment.converter}'(으)로 설정되었습니다.")
    print(f"✅ FFprobe 실행 경로가 '{AudioSegment.ffprobe}'(으)로 설정되었습니다.")
except Exception as e:
    print(f"🚨 오류: FFmpeg/FFprobe 경로 설정 중 문제가 발생했습니다: {e}")
    print("\n💡 해결 방법:")
    print("1. FFmpeg이 'ffmpeg/bin' 폴더 안에 올바르게 위치하는지 확인해주세요.")
    sys.exit(1)

# --- FFmpeg/FFprobe 경로 설정 끝 ---


def convert_m4a_to_wav(m4a_path):
    """
    M4A 파일을 WAV 파일로 변환합니다.
    """
    base_name = os.path.splitext(m4a_path)[0]
    wav_path = base_name + ".wav"
    try:
        # 이 시점에서 pydub은 ffmpeg_path와 ffprobe_path를 사용하여 작업을 시도합니다.
        audio = AudioSegment.from_file(m4a_path, format="m4a")
        
        # 음성 인식을 위해 오디오를 16kHz 모노로 변환합니다.
        audio = audio.set_frame_rate(16000).set_channels(1)
        
        audio.export(wav_path, format="wav")
        print(f"✨ '{m4a_path}' 파일이 '{wav_path}'로 성공적으로 변환되었습니다.")
        return wav_path
    except Exception as e:
        print(f"🚨 오류: M4A 파일을 WAV로 변환하는 중 문제가 발생했습니다: {e}")
        print("   - FFmpeg 및 FFprobe 실행 파일이 'ffmpeg\\bin' 폴더 안에 정확히 위치하는지 확인해 주세요.")
        print("   - 변환하려는 M4A 파일 이름이나 경로에 한글, 공백, 특수문자가 포함되어 있다면, 영어/숫자로만 된 이름으로 변경해 보세요.")
        return None

def transcribe_audio_to_text(audio_path, language="ko-KR"):
    """
    오디오 파일을 텍스트로 변환합니다.
    긴 오디오 파일의 경우, 음성이 없는 부분을 기준으로 분할하여 처리합니다.
    """
    recognizer = sr.Recognizer()
    
    try:
        # 오디오 파일을 pydub으로 로드
        sound = AudioSegment.from_wav(audio_path)
        
        # 음성이 없는 부분을 기준으로 오디오를 분할합니다.
        # min_silence_len: 최소 700ms의 침묵을 분할 기준으로 사용
        # silence_thresh: -40dBFS 이하를 침묵으로 간주
        # keep_silence: 분할된 오디오 앞뒤에 300ms의 침묵을 유지
        from pydub.silence import split_on_silence
        chunks = split_on_silence(
            sound,
            min_silence_len=700,
            silence_thresh=sound.dBFS - 14,
            keep_silence=300
        )

        if not chunks:
            print("⚠️ 경고: 오디오에서 음성을 감지할 수 없었습니다.")
            return None

        print(f"✅ 오디오를 {len(chunks)}개의 조각으로 나누었습니다. 변환을 시작합니다.")
        
        full_text = ""
        # 임시 파일을 저장할 디렉토리 생성
        temp_dir = "temp_chunks"
        if not os.path.exists(temp_dir):
            os.makedirs(temp_dir)

        # 각 조각을 순회하며 텍스트로 변환
        for i, audio_chunk in enumerate(chunks):
            chunk_filename = os.path.join(temp_dir, f"chunk{i}.wav")
            audio_chunk.export(chunk_filename, format="wav")
            
            try:
                with sr.AudioFile(chunk_filename) as source:
                    audio_data = recognizer.record(source)
                    print(f"🔄 {i+1}/{len(chunks)}번째 조각을 변환 중...")
                    text = recognizer.recognize_google(audio_data, language=language)
                    full_text += f"{i+1} = {text}\n"
            except sr.UnknownValueError:
                print(f"  - {i+1}번째 조각을 이해할 수 없습니다. (음성 없음)")
                full_text += f"{i+1} = \n"
            except sr.RequestError as e:
                print(f"  - {i+1}번째 조각 처리 중 API 오류 발생: {e}")
                full_text += f"{i+1} = \n"
            finally:
                # 임시 청크 파일 삭제
                os.remove(chunk_filename)
        
        # 임시 디렉토리 삭제
        os.rmdir(temp_dir)
        
        return full_text.strip()

    except Exception as e:
        print(f"🚨 오류: 오디오 파일 처리 중 예상치 못한 문제가 발생했습니다: {e}")
        return None

# --- 메인 실행 부분 ---
if __name__ == "__main__":
    # 여기에 변환하고자 하는 M4A 파일의 경로를 입력하세요.
    # !!! 중요: 'your_audio_file.m4a'를 실제 M4A 파일의 경로와 이름으로 바꿔주세요!
    # 스크립트와 같은 폴더에 파일을 두면 이름만 입력해도 됩니다.
    # .env 파일에서 환경 변수를 로드합니다.
    load_dotenv()

    m4a_file_path = os.getenv("file_path")

    if not os.path.exists(m4a_file_path):
        print(f"🚨 오류: 지정된 M4A 파일을 찾을 수 없습니다: '{m4a_file_path}'")
        print("파일 경로를 올바르게 입력했는지 확인해 주세요. (스크립트와 같은 폴더에 있거나, 전체 경로를 명시해야 합니다.)")
        sys.exit(1) # 파일이 없으면 더 이상 진행하지 않고 종료

    print(f"✅ '{m4a_file_path}' 파일 처리를 시작합니다.")

    # 1. M4A 파일을 WAV로 변환
    wav_file = convert_m4a_to_wav(m4a_file_path)

    if wav_file:
        # 2. WAV 파일을 텍스트로 변환
        transcribed_content = transcribe_audio_to_text(wav_file, language="ko-KR")

        if transcribed_content:
            print("\n--- 🎉 변환된 텍스트 결과 🎉 ---")
            print(transcribed_content)

            # 변환된 텍스트를 파일로 저장
            output_text_file = os.path.splitext(m4a_file_path)[0] + ".txt"
            try:
                with open(output_text_file, "w", encoding="utf-8") as f:
                    f.write(transcribed_content)
                print(f"\n💾 변환된 텍스트가 '{output_text_file}' 파일로 저장되었습니다.")
            except Exception as e:
                print(f"🚨 오류: 텍스트 파일을 저장하는 중 문제가 발생했습니다: {e}")
        else:
            print("❌ 텍스트 변환에 실패했습니다.")

        # 사용 후 생성된 임시 WAV 파일 삭제 (선택 사항)
        try:
            os.remove(wav_file)
            print(f"🗑️ 임시 WAV 파일 '{wav_file}'이(가) 성공적으로 삭제되었습니다.")
        except Exception as e:
            print(f"⚠️ 경고: 임시 WAV 파일 삭제 중 오류 발생: {e}")
    else:
        print("❌ M4A 파일을 WAV로 변환할 수 없어 텍스트 변환을 진행할 수 없습니다.")