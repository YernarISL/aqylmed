/* eslint-disable react-refresh/only-export-components -- the provider, hook and helpers live together */
/**
 * Two UI languages: English (keys) and Russian (dictionary below). No dependency:
 *   const { t, lang } = useI18n();  t("Start case")  t("{n} cases", { n: 3 })
 * A missing translation falls back to the English key, so the UI never shows an empty string.
 * `translate()` works outside React too (API error messages).
 * The chosen language is stored in localStorage; the default comes from the browser.
 */
import { createContext, useContext, useState, type ReactNode } from "react";

export type Lang = "en" | "ru";
export const LANGS: Lang[] = ["en", "ru"];
const STORAGE_KEY = "lang";

const RU: Record<string, string> = {
  // ---- layout / auth
  Cases: "Кейсы",
  History: "История",
  "Textbook chat": "Чат по учебникам",
  "Case templates": "Шаблоны кейсов",
  "Chat logs": "Логи чата",
  Textbooks: "Учебники",
  "Log out": "Выйти",
  student: "студент",
  teacher: "преподаватель",
  admin: "администратор",
  "Sign in": "Войти",
  "Clinical case simulator and textbook assistant.": "Симулятор клинических случаев и помощник по учебникам.",
  Email: "Email",
  Password: "Пароль",
  "Signing in…": "Вход…",
  "No account?": "Нет аккаунта?",
  Register: "Зарегистрироваться",
  "Create a student account": "Регистрация студента",
  "First name": "Имя",
  "Last name": "Фамилия",
  University: "Университет",
  "Password (min. 8 characters)": "Пароль (минимум 8 символов)",
  "Creating…": "Создаём…",
  "Create account": "Создать аккаунт",
  "Already registered?": "Уже зарегистрированы?",
  Language: "Язык",

  // ---- catalog
  "Clinical cases": "Клинические случаи",
  Difficulty: "Сложность",
  Any: "Любая",
  Easy: "Лёгкий",
  Medium: "Средний",
  Hard: "Сложный",
  easy: "лёгкий",
  medium: "средний",
  hard: "сложный",
  "Case in progress:": "Незавершённый кейс:",
  Resume: "Продолжить",
  All: "Все",
  "{n} cases": "Кейсов: {n}",
  Male: "Мужчина",
  Female: "Женщина",
  "y.o.": "лет",
  "Starting…": "Запуск…",
  "Start case": "Начать кейс",
  "No cases match the filter.": "Нет кейсов по этому фильтру.",
  "{message}\n\nStart \"{title}\" anyway?": "{message}\n\nВсё равно начать «{title}»?",
  "Internal Medicine": "Терапия",
  Neurology: "Неврология",
  Surgery: "Хирургия",

  // ---- history
  "My attempts": "Мои попытки",
  "No completed cases yet.": "Пока нет завершённых кейсов.",
  "Pick a case": "Выберите кейс",
  "to get started.": "чтобы начать.",
  Date: "Дата",
  Case: "Кейс",
  Specialty: "Специальность",
  Score: "Баллы",
  Result: "Результат",
  "Correct diagnosis": "Верный диагноз",
  "Related diagnosis — partial credit": "Смежный диагноз — частичный балл",
  "Incorrect diagnosis": "Неверный диагноз",

  // ---- textbook chat
  "Textbook assistant": "Помощник по учебникам",
  "Answers come only from the indexed course textbooks, with page citations.":
    "Ответы — только из загруженных учебников курса, со ссылками на страницы. Спрашивать можно на русском или английском.",
  "e.g. What are the ECG signs of an anterior STEMI?": "Например: какие признаки переднего инфаркта с подъёмом ST на ЭКГ?",
  "Searching…": "Ищем…",
  Ask: "Спросить",
  "Searching the textbooks…": "Ищем в учебниках…",
  "{s} s": "{s} с",
  "p.": "с.",
  "Hide fragment": "Скрыть фрагмент",
  "Open fragment": "Открыть фрагмент",
  "Loading…": "Загрузка…",

  // ---- attempt
  "This attempt was abandoned and can no longer be continued.": "Эта попытка прервана, продолжить её нельзя.",
  "Back to cases": "К списку кейсов",
  "Type a question": "Введите вопрос",
  "Abandon this case? Your progress will be lost.": "Прервать кейс? Прогресс будет потерян.",
  "Abandon case": "Прервать кейс",
  "Vital signs": "Показатели",
  Temperature: "Температура",
  "Heart rate": "ЧСС",
  "Blood pressure": "АД",
  "Resp. rate": "ЧДД",
  bpm: "уд/мин",
  mmHg: "мм рт. ст.",
  "/min": "/мин",
  Interview: "Опрос пациента",
  "Patient is answering…": "Пациент отвечает…",
  "Ask the patient a question…": "Задайте вопрос пациенту (на русском или английском)…",
  "Examinations & tests": "Осмотр и обследования",
  ordered: "назначено",
  "Submit final diagnosis {code} — {name}? The case becomes read-only.":
    "Отправить итоговый диагноз {code} — {name}? После этого кейс нельзя будет изменить.",
  "Final diagnosis (ICD-10)": "Итоговый диагноз (МКБ-10)",
  Change: "Изменить",
  "Search by code or name, e.g. I21, infarction or инфаркт": "Поиск по коду или названию, например I21 или инфаркт",
  "No matching codes.": "Ничего не найдено.",
  "Submitting…": "Отправка…",
  "Submit diagnosis": "Отправить диагноз",
  You: "Вы",
  Patient: "Пациент",
  "no key category": "без ключевой категории",

  // test catalogue (names stay English in the API — only the label is translated)
  "Physical examination": "Физикальный осмотр",
  Laboratory: "Лабораторные",
  Instrumental: "Инструментальные",
  "General inspection": "Общий осмотр",
  "Lung auscultation": "Аускультация лёгких",
  "Lung percussion": "Перкуссия лёгких",
  "Heart auscultation": "Аускультация сердца",
  "Abdominal palpation": "Пальпация живота",
  "Neurological examination": "Неврологический осмотр",
  "Complete blood count": "Общий анализ крови",
  Urinalysis: "Общий анализ мочи",
  "Blood biochemistry": "Биохимия крови",
  "C-reactive protein": "С-реактивный белок",
  "Troponin I": "Тропонин I",
  "Lipid profile": "Липидный профиль",
  "Blood glucose": "Глюкоза крови",
  "Serum iron and ferritin": "Сывороточное железо и ферритин",
  "Coagulation panel": "Коагулограмма",
  ECG: "ЭКГ",
  "Chest X-ray": "Рентгенография грудной клетки",
  "Abdominal ultrasound": "УЗИ органов брюшной полости",
  Echocardiography: "Эхокардиография",
  "Head CT": "КТ головы",
  "Pulse oximetry": "Пульсоксиметрия",

  // ---- result
  "No textbook reference found.": "Ссылка на учебник не найдена.",
  "History taking": "Сбор анамнеза",
  Examinations: "Обследования",
  Diagnosis: "Диагноз",
  submitted: "отправлено",
  "Your answer": "Ваш ответ",
  Correct: "Верный",
  Differential: "Дифференциальный диагноз",
  "{a} of {b} key categories covered · {q} questions asked":
    "Охвачено ключевых категорий: {a} из {b} · задано вопросов: {q}",
  Missed: "Пропущено",
  "{n} ordered · {k} of {m} key tests": "Назначено: {n} · ключевых: {k} из {m}",
  "Missed key tests": "Пропущенные ключевые обследования",
  "Case log": "Журнал кейса",
  "Each question is tagged with the key history category it covered.":
    "Каждый вопрос помечен ключевой категорией анамнеза, которую он охватил.",

  // ---- textbooks
  'Delete "{title}" and its index?': "Удалить «{title}» и его индекс?",
  Title: "Название",
  Author: "Автор",
  Lang: "Язык",
  Status: "Статус",
  Pages: "Страниц",
  Chunks: "Фрагментов",
  Reindex: "Переиндексировать",
  Delete: "Удалить",
  "No textbooks uploaded yet.": "Учебники ещё не загружены.",
  "Upload a PDF": "Загрузить PDF",
  File: "Файл",
  English: "Английский",
  Russian: "Русский",
  Kazakh: "Казахский",
  "Uploading…": "Загрузка…",
  Upload: "Загрузить",
  processing: "обработка",
  ready: "готов",
  failed: "ошибка",

  // ---- admin: cases
  "All statuses": "Все статусы",
  Published: "Опубликован",
  Draft: "Черновик",
  "New case": "Новый кейс",
  Code: "Код",
  published: "опубликован",
  draft: "черновик",
  Edit: "Редактировать",
  Unpublish: "Снять с публикации",
  Publish: "Опубликовать",
  "No cases.": "Кейсов нет.",
  "Generate a draft with AI": "Сгенерировать черновик с ИИ",
  "The model writes a draft only. Review it before publishing to students.":
    "Модель пишет только черновик. Проверьте его перед публикацией для студентов.",
  Disease: "Заболевание",
  "e.g. Community-acquired pneumonia": "например, внебольничная пневмония",
  "Generating…": "Генерация…",
  Generate: "Сгенерировать",
  "New case template": "Новый шаблон кейса",
  "Edit case #{id}": "Редактирование кейса #{id}",
  "Edit the template as JSON. Set": "Шаблон редактируется как JSON. Установите",
  to: "в значение",
  "to show it to students.": ", чтобы показать его студентам.",
  "Back to list": "К списку",
  "Saving…": "Сохранение…",
  Save: "Сохранить",
  Saved: "Сохранено",
  "Invalid JSON: {msg}": "Некорректный JSON: {msg}",

  // ---- admin: chat logs
  "Chatbot logs": "Логи чат-бота",
  Refresh: "Обновить",
  "Questions (all time)": "Вопросов (всего)",
  "Fallback share (last {n})": "Доля «не найдено» (последние {n})",
  "Median latency": "Медианное время ответа",
  "Max latency": "Максимальное время ответа",
  Time: "Время",
  Question: "Вопрос",
  Answer: "Ответ",
  "Best similarity": "Лучшее сходство",
  Citations: "Цитаты",
  Latency: "Время ответа",
  fallback: "не найдено",
  answered: "ответ",
  "No questions yet.": "Вопросов пока нет.",

  // ---- errors (client + backend `detail` texts)
  "Something went wrong": "Что-то пошло не так",
  "Request failed ({status})": "Ошибка запроса ({status})",
  "Server is unreachable": "Сервер недоступен",
  "Attempt is read-only (already submitted or abandoned)": "Попытка доступна только для чтения (уже отправлена или прервана)",
  "Attempt not found": "Попытка не найдена",
  "Case generation needs a real LLM (LLM_PROVIDER=gemini)": "Для генерации кейса нужна реальная LLM (LLM_PROVIDER=gemini)",
  "Case not found": "Кейс не найден",
  "Case not available": "Кейс недоступен",
  "Choose a diagnosis from the ICD-10 list": "Выберите диагноз из списка МКБ-10",
  "Fragment not found": "Фрагмент не найден",
  "Only PDF files are accepted": "Принимаются только PDF-файлы",
  "Textbook not found": "Учебник не найден",
  "You have an active case. Starting a new one will discard its progress.":
    "У вас есть незавершённый кейс. Если начать новый, его прогресс будет потерян.",
  "Unknown test": "Неизвестное обследование",
  "Wrong email or password": "Неверный email или пароль",
  "Email is already registered": "Этот email уже зарегистрирован",
  "Not enough permissions": "Недостаточно прав",
  "Invalid or expired token": "Сессия истекла, войдите снова",
};

const DICTS: Record<Lang, Record<string, string>> = { en: {}, ru: RU };

const initialLang = (): Lang => {
  try {
    const saved = localStorage.getItem(STORAGE_KEY);
    if (saved === "en" || saved === "ru") return saved;
  } catch {
    /* storage unavailable — use the browser language */
  }
  return typeof navigator !== "undefined" && navigator.language?.toLowerCase().startsWith("ru") ? "ru" : "en";
};

let current: Lang = initialLang();
if (typeof document !== "undefined") document.documentElement.lang = current;

type Vars = Record<string, string | number>;

/** Translate an English UI string into the current language and fill {placeholders}. */
export const translate = (key: string, vars?: Vars): string => {
  const text = DICTS[current][key] ?? key;
  return vars ? text.replace(/\{(\w+)\}/g, (m, k: string) => (k in vars ? String(vars[k]) : m)) : text;
};

export const currentLang = (): Lang => current;

interface I18n {
  lang: Lang;
  setLang: (lang: Lang) => void;
  t: (key: string, vars?: Vars) => string;
}

const I18nContext = createContext<I18n | null>(null);

export function I18nProvider({ children }: { children: ReactNode }) {
  const [lang, setLangState] = useState<Lang>(current);

  const setLang = (next: Lang) => {
    current = next;
    document.documentElement.lang = next;
    try {
      localStorage.setItem(STORAGE_KEY, next);
    } catch {
      /* not critical */
    }
    setLangState(next);
  };

  // `lang` in the value makes consumers re-render when the language changes
  const value: I18n = { lang, setLang, t: (key, vars) => translate(key, vars) };
  return <I18nContext.Provider value={value}>{children}</I18nContext.Provider>;
}

export function useI18n(): I18n {
  const ctx = useContext(I18nContext);
  if (!ctx) throw new Error("useI18n must be used inside <I18nProvider>");
  return ctx;
}

/** EN / RU switch for the header and the auth pages. */
export function LangSwitch({ className }: { className?: string }) {
  const { lang, setLang } = useI18n();
  return (
    <div className={className} role="group" aria-label="Language">
      {LANGS.map((l) => (
        <button
          key={l}
          type="button"
          aria-pressed={lang === l}
          onClick={() => setLang(l)}
          style={{
            padding: "2px 8px",
            fontSize: "0.8rem",
            fontWeight: lang === l ? 700 : 400,
            opacity: lang === l ? 1 : 0.6,
            background: "transparent",
            color: "inherit",
            border: "1px solid currentColor",
            borderRadius: l === "en" ? "6px 0 0 6px" : "0 6px 6px 0",
            cursor: "pointer",
          }}
        >
          {l.toUpperCase()}
        </button>
      ))}
    </div>
  );
}
