

import vk_api
from vk_api.bot_longpoll import VkBotLongPoll, VkBotEventType
from vk_api.utils import get_random_id
from vk_api.longpoll import VkLongPoll, VkEventType
import os
from dotenv import load_dotenv


# --- НАСТРОЙКИ ---
TOKEN = "ваш_ключ_доступа_сообщества"  # Ключ доступа из настроек сообщества
load_dotenv()

TOKEN = os.getenv("TOKEN")
GROUP_ID = os.getenv("GROUP_ID")  # ID вашего сообщества (число)


def main():
    # 1. Авторизация
    vk_session = vk_api.VkApi(token=TOKEN)
    vk = vk_session.get_api()

    # 2. Инициализация Long Poll для сообщества
    longpoll = VkLongPoll(vk_session, group_id=GROUP_ID)

    print("Бот запущен. Ожидание сообщений...")

    # 3. Бесконечный цикл прослушивания событий
    for event in longpoll.listen():
        # Нас интересуют только новые входящие сообщения
        if event.type == VkEventType.MESSAGE_NEW:
            print('Новое сообщение:')

            if event.from_me:
                print('От меня для: ', end='')
            elif event.to_me:
                print('Для меня от: ', end='')

            if event.from_user:
                print(event.user_id)
            elif event.from_chat:
                print(event.user_id, 'в беседе', event.chat_id)
            elif event.from_group:
                print('группы', event.group_id)

            print('Текст: ', event.text)
            print()

        elif event.type == VkEventType.USER_TYPING:
            print('Печатает ', end='')

            if event.from_user:
                print(event.user_id)
            elif event.from_group:
                print('администратор группы', event.group_id)

        elif event.type == VkEventType.USER_TYPING_IN_CHAT:
            print('Печатает ', event.user_id, 'в беседе', event.chat_id)

        elif event.type == VkEventType.USER_ONLINE:
            print('Пользователь', event.user_id, 'онлайн', event.platform)

        elif event.type == VkEventType.USER_OFFLINE:
            print('Пользователь', event.user_id, 'оффлайн', event.offline_type)

        else:
            print(event.type, event.raw[1:])



import vk_api
from vk_api.utils import get_random_id


def send_message(vk, peer_id: int, text: str, attachment: str = None, keyboard: str = None) -> int | None:
    """
    Отправляет сообщение от имени сообщества.

    :param vk:         объект API (результат vk_session.get_api())
    :param peer_id:    ID получателя (user_id для личных сообщений или peer_id для беседы)
    :param text:       текст сообщения
    :param attachment: вложения, например "photo123_456,doc789_012" (опционально)
    :param keyboard:   JSON-клавиатура (опционально)
    :return:           message_id отправленного сообщения или None при ошибке
    """
    try:
        response = vk.messages.send(
            user_id=peer_id,
            # peer_id=peer_id,
            message=text,
            random_id=get_random_id(),  # обязателен во избежание дублей
            attachment=attachment,
            # keyboard=keyboard,
        )
        return response  # vk_api возвращает message_id (int)
    except vk_api.exceptions.ApiError as e:
        print(f"[VK API] Ошибка отправки peer_id={peer_id}: {e}")
        return None
    except Exception as e:
        print(f"[Ошибка] Не удалось отправить сообщение: {e}")
        return None

if __name__ == '__main__':

    # login, password = '+79224817287', 'S1_sFukU$AoT€0413'

    # main()
    vk_session = vk_api.VkApi(token=TOKEN)
    vk = vk_session.get_api()
    send_message(vk, 460450332, "Чо каво сучары!!!")

