/** Short names for the API types generated from FastAPI's OpenAPI (schema.d.ts). */
import type { components } from './schema'

type Schemas = components['schemas']

export type Me = Schemas['MeOut']
export type Role = Me['role']
export type TokenOut = Schemas['TokenOut']
export type Health = Schemas['HealthOut']
export type AssignmentSummary = Schemas['AssignmentSummary']
export type AssignmentDetail = Schemas['AssignmentDetail']
export type Progress = NonNullable<AssignmentSummary['my_progress']>
export type TaskPublic = Schemas['TaskPublic']
export type SessionBrief = Schemas['SessionBrief']
export type SessionOut = Schemas['SessionOut']
export type TwinOut = Schemas['TwinOut']
export type AssignmentSubmissions = Schemas['AssignmentSubmissionsOut']
export type StudentRow = Schemas['StudentRow']
export type SubmissionOut = Schemas['SubmissionOut']
export type AnswerOut = Schemas['AnswerOut']
export type SubmitIn = Schemas['SubmitIn']
export type Conversation = Schemas['ConversationOut']
export type TutorMessage = Schemas['TutorMessageOut']
export type Proposal = Schemas['ProposalOut']
export type Citation = Schemas['CitationOut']
export type Course = Schemas['CourseOut']
export type MaterialDocument = Schemas['DocumentOut']

/** One entry of a twin's ``param_schema.properties`` (a small JSON Schema). */
export interface ParamSpec {
  type: 'number'
  title?: string
  unit?: string
  minimum?: number
  maximum?: number
  step?: number
  default: number
  enum?: number[]
  'x-enum-labels'?: string[]
}

export function paramSpecs(twin: TwinOut): Record<string, ParamSpec> {
  return (twin.param_schema.properties ?? {}) as Record<string, ParamSpec>
}
