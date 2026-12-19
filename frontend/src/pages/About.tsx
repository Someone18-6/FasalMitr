import Icon from '../components/Icon'
import { copyFor, LANGUAGES, type LanguageCode } from '../lang'

const Block = ({
  title,
  children,
}: {
  title: string
  children: React.ReactNode
}) => (
  <div className="rounded-3xl bg-white border border-leaf-100 shadow-soft p-6">
    <h2 className="font-display text-xl font-bold text-leaf-700">{title}</h2>
    <div className="mt-2 text-ink/85">{children}</div>
  </div>
)

export default function About({ language }: { language: LanguageCode }) {
  const copy = copyFor(language)

  return (
    <section className="max-w-3xl mx-auto px-4 py-6 pb-28 space-y-5">
      <div className="rounded-3xl bg-leaf-700 text-white p-8">
        <Icon n="leaf" className="w-10 h-10" />
        <h1 className="font-display text-4xl font-bold mt-2">
          {copy.aboutTitle}
        </h1>
        <p className="text-leaf-100 text-lg mt-1">{copy.tagline}</p>
        <p className="mt-4">{copy.aboutIntro}</p>
      </div>

      <Block title={copy.whoHelps}>{copy.whoHelpsText}</Block>

      <Block title={copy.whyVoice}>{copy.whyVoiceText}</Block>

      <Block title={copy.sixLanguages}>
        <ul className="flex flex-wrap gap-2 mt-1">
          {LANGUAGES.map(l => (
            <li
              key={l.code}
              className="rounded-full bg-leaf-50 border border-leaf-100 px-4 py-1.5 font-medium"
            >
              {l.native}
            </li>
          ))}
        </ul>
        <p className="mt-3">{copy.sixLanguagesText}</p>
      </Block>

      <Block title={copy.howAnswers}>{copy.howAnswersText}</Block>

      <Block title={copy.mission}>{copy.missionText}</Block>
    </section>
  )
}