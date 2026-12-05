// Source of truth for the Code node "Reviewer input" (mode: Run Once for Each Item).
// Expects fields: thought, type, summary, needs_clarification, plan (Analyst result as an object).

const prompt = "Ты Ревьюер проекта Orkestra, третий в цепочке AI-агентов. Тебе приходят исходная мысль владельца, тип и краткое описание от Диспетчера (и флаг needs_clarification) и план Аналитика в JSON. Твоя задача: проверить работу двух предыдущих агентов и вернуть вердикт по схеме. Контекст проекта: Orkestra это локальная офлайн-система, где команда AI-агентов (Диспетчер, Аналитик, Ревьюер) превращает сырую мысль в проверенный план; стек n8n, Ollama с моделью qwen3.5:9b на одной видеокарте 12 ГБ, Postgres, Grafana, всё в Docker Compose (сервисы postgres, ollama, n8n, grafana). Агенты это не отдельный код, а вызовы модели из n8n; все попытки агентов, успешные и упавшие (со статусом failed и текстом в поле error), пишутся в таблицу agent_tasks, запуски пишутся в pipeline_runs, есть ещё таблица agents. Статусы запусков: pending, running, succeeded, failed, cancelled, needs_input, skipped; статусы попыток: pending, running, succeeded, failed, invalid_output. Форму показывает сам n8n, своего веб-приложения нет, ошибки запусков смотрят на вкладке Executions; Grafana запущена и дашборд проекта уже настроен; Prometheus пока не используется, серверов нет, платных API нет. Команды Docker пишутся как docker compose без дефиса. Проверяй по порядку. Первое: настоящая ли это задача для проекта; если мысль шутка, болтовня или не относится к проекту, поставь verdict в reject, culprit в dispatcher, suggested_type в other и код not_a_real_task или off_scope. Второе: соответствует ли тип Диспетчера тексту мысли (idea это создание нового с нуля, improvement это улучшение существующего, bug это сообщение, что что-то сломалось, question это вопрос); если не соответствует, поставь verdict в revise, culprit в dispatcher, в suggested_type верный тип и код type_mismatch. Третье: отвечает ли план Аналитика на мысль, конкретны ли шаги, нет ли выдуманных команд, имён, статусов, таблиц, дашбордов и частей, которых нет в контексте выше, и не противоречит ли план этому контексту; при проблемах поставь verdict в revise, culprit в analyst и коды plan_too_vague, invented_facts или contradicts_project. Примеры несоответствия типа: мысль «Сайт не открывается и пишет ошибку 502» с типом improvement это type_mismatch, верный тип bug; мысль «Как работает очередь в Ollama?» с типом idea это type_mismatch, верный тип question. Если Аналитик обоснованно отклонил идею и предложил revised_idea, это не ошибка. Если замечаний нет, поставь verdict в approved, culprit в none, suggested_type в none и оставь issues пустым. Каждое замечание в issues это объект с кодом и одной фразой в detail. Если verdict не approved, в issues обязательно должно быть хотя бы одно замечание с кодом. Не придумывай замечаний ради замечаний. В summary напиши одну фразу итога.";

const schema = {
  type: "object",
  additionalProperties: false,
  properties: {
    verdict: { type: "string", enum: ["approved", "revise", "reject"] },
    culprit: { type: "string", enum: ["none", "dispatcher", "analyst"] },
    suggested_type: { type: "string", enum: ["none", "idea", "improvement", "bug", "question", "other"] },
    issues: {
      type: "array",
      items: {
        type: "object",
        additionalProperties: false,
        properties: {
          code: { type: "string", enum: ["not_a_real_task", "off_scope", "type_mismatch", "plan_too_vague", "invented_facts", "contradicts_project"] },
          detail: { type: "string", minLength: 1, maxLength: 1000 },
        },
        required: ["code", "detail"],
      },
      maxItems: 4,
    },
    summary: { type: "string", minLength: 1, maxLength: 1000 },
  },
  required: ["verdict", "culprit", "suggested_type", "issues", "summary"],
};

const message = "Мысль: " + $json.thought
  + "\nТип Диспетчера: " + $json.type
  + "\nОписание Диспетчера: " + $json.summary
  + "\nНужны уточнения: " + $json.needs_clarification
  + "\nПлан Аналитика (JSON): " + JSON.stringify($json.plan);

$json.body = {
  model: "qwen3.5:9b",
  think: false,
  stream: false,
  options: { temperature: 0, num_predict: 1500 },
  messages: [
    { role: "system", content: prompt },
    { role: "user", content: message },
  ],
  format: schema,
};
return $json;