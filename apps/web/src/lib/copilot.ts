import { copilotEndpoint } from "./copilot-link";

export type CopilotLang = "fa" | "en";

/** What a sourcer most often asks Resana Copilot, shown in the command menu before they type. */
export const COPILOT_SUGGESTIONS: Record<CopilotLang, string[]> = {
  en: [
    "Find senior Go developers in Tehran in our talent bank",
    "Which talent pools have gone quiet in the last 30 days?",
    "Who replied that they are interested in our last campaign?",
  ],
  fa: [
    "در بانک استعداد ما برنامه‌نویس ارشد Go در تهران پیدا کن",
    "کدام استخرهای استعداد در ۳۰ روز گذشته بی‌تحرک مانده‌اند؟",
    "چه کسانی به کمپین آخر ما پاسخ «علاقه‌مندم» داده‌اند؟",
  ],
};

const BY_ROUTE: { match: RegExp; en: string[]; fa: string[] }[] = [
  {
    match: /^\/talent/,
    en: [
      "Who in our talent bank fits a senior Go role?",
      "Which records have gone quiet for six months?",
      "Whose CV is more than two years old?",
    ],
    fa: [
      "چه کسانی در بانک استعداد ما برای نقش ارشد Go مناسب‌اند؟",
      "کدام رکوردها شش ماه است بی‌تعامل مانده‌اند؟",
      "رزومه‌ی چه کسانی بیش از دو سال قدمت دارد؟",
    ],
  },
  {
    match: /^\/pools/,
    en: [
      "Which pools have gone quiet in the last 30 days?",
      "Suggest people to add to the backend pool",
      "Which pool is closest to an open job?",
    ],
    fa: [
      "کدام استخرها در ۳۰ روز گذشته بی‌تحرک مانده‌اند؟",
      "برای استخر بک‌اند افراد مناسب پیشنهاد بده",
      "کدام استخر به یک شغل باز نزدیک‌تر است؟",
    ],
  },
  {
    match: /^\/campaigns/,
    en: [
      "Who replied that they are interested in our last campaign?",
      "Draft a warm-up message for the design pool",
      "Which campaign had the best reply rate?",
    ],
    fa: [
      "چه کسانی به کمپین آخر ما پاسخ «علاقه‌مندم» داده‌اند؟",
      "برای استخر طراحی یک پیام آشنایی پیش‌نویس کن",
      "کدام کمپین بهترین نرخ پاسخ را داشت؟",
    ],
  },
  {
    match: /^\/(search|network)/,
    en: [
      "Find senior Go developers in Tehran",
      "Find product designers who have worked in fintech",
      "Who do we know at companies like ours?",
    ],
    fa: [
      "برنامه‌نویس ارشد Go در تهران پیدا کن",
      "طراح محصول با سابقه‌ی فین‌تک پیدا کن",
      "در شرکت‌های مشابه ما چه کسانی را می‌شناسیم؟",
    ],
  },
  {
    match: /^\/reports/,
    en: [
      "How fresh is our talent bank?",
      "Which sources bring the people we end up hiring?",
      "Where should we ask for consent again?",
    ],
    fa: [
      "بانک استعداد ما چقدر تازه است؟",
      "کدام منابع افرادی را می‌آورند که در نهایت استخدام می‌شوند؟",
      "کجا باید دوباره رضایت بگیریم؟",
    ],
  },
  {
    match: /^\/imports/,
    en: [
      "What did the last import add, and what was skipped?",
      "Which imported records look like duplicates?",
      "Which records are missing contact details?",
    ],
    fa: [
      "آخرین ورود داده چه چیزی افزود و چه چیزی رد شد؟",
      "کدام رکوردهای واردشده تکراری به نظر می‌رسند؟",
      "کدام رکوردها اطلاعات تماس ندارند؟",
    ],
  },
];

export function suggestionsFor(pathname: string, lang: CopilotLang): string[] {
  const route = BY_ROUTE.find((entry) => entry.match.test(pathname));
  return route ? route[lang] : COPILOT_SUGGESTIONS[lang];
}

/**
 * Core's copilot address on the Resana Hire Stack, or null when Ahanroba runs on its own. Read on
 * the server at request time, never baked into the build; anything that is not http(s) is ignored.
 */
export function copilotUrl(): string | null {
  const core = process.env.RESANA_HIRE_CORE_URL?.replace(/\/+$/, "");
  return copilotEndpoint(process.env.RESANA_COPILOT_URL ?? (core ? core + "/copilot" : undefined));
}

type CopilotHref = (url: string, lang: CopilotLang, goal: string) => string;

/** The caller may supply a goal. Only the product and language belong in the URL. */
export const copilotHref: CopilotHref = (url, lang) => {
  const query = new URLSearchParams({ from: "ahanroba", lang });
  return `${url}?${query}`;
};

/** Ordered playbooks work independently of the optional inline briefing and chat services. */
export function workflowsUrl(): string | null {
  return copilotEndpoint(process.env.RESANA_WORKFLOWS_URL ?? process.env.RESANA_COPILOT_URL);
}
