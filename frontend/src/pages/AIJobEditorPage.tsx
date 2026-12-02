import { useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { fetchCompanies } from '@/services/companyApi'
import {
  generateJobApi,
  getJobDetailApi,
  listJobVersionsApi,
  regenerateJobApi,
  updateJobManuallyApi,
  validateJobApi,
} from '@/services/jobGenerationApi'
import type { CompanySummary } from '@/types/company'
import type {
  DuplicateJobMatch,
  JobGenerationVersion,
  JobQualityEvaluation,
  JobRecord,
} from '@/types/jobGeneration'

export function AIJobEditorPage() {
  const [searchParams] = useSearchParams()
  const initialJobId = searchParams.get('jobId')

  const [companies, setCompanies] = useState<CompanySummary[]>([])
  const [companyId, setCompanyId] = useState('')
  const [roleTitle, setRoleTitle] = useState('')
  const [department, setDepartment] = useState('Engineering')
  const [employmentType, setEmploymentType] = useState('FULL_TIME')
  const [workplaceType, setWorkplaceType] = useState('ONSITE')
  const [seniorityLevel, setSeniorityLevel] = useState('Senior')
  const [location, setLocation] = useState('')
  const [skillsText, setSkillsText] = useState('Python, FastAPI, PostgreSQL')
  const [benefitsText, setBenefitsText] = useState('')
  const [salaryMin, setSalaryMin] = useState('')
  const [salaryMax, setSalaryMax] = useState('')
  const [salaryCurrency, setSalaryCurrency] = useState('USD')
  const [additionalInstructions, setAdditionalInstructions] = useState('')

  const [activeJob, setActiveJob] = useState<JobRecord | null>(null)
  const [currentVersion, setCurrentVersion] = useState<JobGenerationVersion | null>(null)
  const [quality, setQuality] = useState<JobQualityEvaluation | null>(null)
  const [versions, setVersions] = useState<JobGenerationVersion[]>([])
  const [duplicates, setDuplicates] = useState<DuplicateJobMatch[]>([])

  // Manual edit fields
  const [editTitle, setEditTitle] = useState('')
  const [editSummary, setEditSummary] = useState('')
  const [editResponsibilities, setEditResponsibilities] = useState('')
  const [editQualifications, setEditQualifications] = useState('')

  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [statusMessage, setStatusMessage] = useState<string | null>(null)

  useEffect(() => {
    fetchCompanies({ page: 1, page_size: 50 })
      .then((res) => {
        setCompanies(res.items)
        if (res.items.length > 0 && !companyId) {
          setCompanyId(res.items[0].id)
        }
      })
      .catch(() => {
        setError('Unable to load client companies.')
      })
  }, [])

  useEffect(() => {
    if (!initialJobId) return
    setLoading(true)
    Promise.all([getJobDetailApi(initialJobId), listJobVersionsApi(initialJobId)])
      .then(([detail, versionList]) => {
        setActiveJob(detail.job)
        setCurrentVersion(detail.current_version)
        setQuality(detail.quality_evaluation)
        setVersions(versionList)
        setCompanyId(detail.job.company_id)
        syncEditorFromJob(detail.job)
      })
      .catch(() => setError('Failed to load job details.'))
      .finally(() => setLoading(false))
  }, [initialJobId])

  function syncEditorFromJob(job: JobRecord) {
    setEditTitle(job.title)
    setEditSummary(job.structured_data.summary || '')
    setEditResponsibilities((job.structured_data.responsibilities || []).join('\n'))
    setEditQualifications(
      (job.structured_data.required_qualifications || []).join('\n'),
    )
  }

  async function handleGenerate(e: React.FormEvent) {
    e.preventDefault()
    if (!companyId || !roleTitle.trim()) {
      setError('Select a company and enter a role title.')
      return
    }
    setLoading(true)
    setError(null)
    setStatusMessage(null)
    try {
      const response = await generateJobApi({
        company_id: companyId,
        role_title: roleTitle.trim(),
        department: department.trim() || undefined,
        employment_type: employmentType,
        workplace_type: workplaceType,
        seniority_level: seniorityLevel.trim() || undefined,
        location: location.trim() || undefined,
        salary_min: salaryMin ? Number(salaryMin) : null,
        salary_max: salaryMax ? Number(salaryMax) : null,
        salary_currency: salaryMin || salaryMax ? salaryCurrency : undefined,
        benefits: benefitsText
          .split(',')
          .map((s) => s.trim())
          .filter(Boolean),
        skills: skillsText
          .split(',')
          .map((s) => s.trim())
          .filter(Boolean),
        responsibilities_seed: [],
        qualifications_seed: [],
        tone: 'professional',
        target_length: 'standard',
        additional_instructions: additionalInstructions.trim() || undefined,
      })
      setActiveJob(response.job)
      setCurrentVersion(response.version)
      setQuality(response.quality_evaluation)
      setDuplicates(response.duplicate_warnings)
      syncEditorFromJob(response.job)
      const versionList = await listJobVersionsApi(response.job.id)
      setVersions(versionList)
      setStatusMessage(
        `Generated v${response.version.version_number} (${response.job.status}).`,
      )
    } catch {
      setError('AI job generation failed. Verify inputs and permissions.')
    } finally {
      setLoading(false)
    }
  }

  async function handleSaveManualEdit() {
    if (!activeJob) return
    setLoading(true)
    setError(null)
    try {
      const detail = await updateJobManuallyApi(activeJob.id, {
        title: editTitle.trim(),
        summary: editSummary.trim(),
        responsibilities: editResponsibilities
          .split('\n')
          .map((s) => s.trim())
          .filter(Boolean),
        required_qualifications: editQualifications
          .split('\n')
          .map((s) => s.trim())
          .filter(Boolean),
      })
      setActiveJob(detail.job)
      setCurrentVersion(detail.current_version)
      setQuality(detail.quality_evaluation)
      const versionList = await listJobVersionsApi(detail.job.id)
      setVersions(versionList)
      setStatusMessage(
        `Saved manual edit as immutable v${detail.job.current_version_number}.`,
      )
    } catch {
      setError('Failed to save manual edit.')
    } finally {
      setLoading(false)
    }
  }

  async function handleValidate() {
    if (!activeJob) return
    setLoading(true)
    setError(null)
    try {
      const res = await validateJobApi(activeJob.id)
      setActiveJob(res.job)
      setQuality(res.quality_evaluation)
      setStatusMessage(`Validation complete: ${res.job.status}.`)
    } catch {
      setError('Validation failed.')
    } finally {
      setLoading(false)
    }
  }

  async function handleRegenerate() {
    if (!activeJob) return
    setLoading(true)
    setError(null)
    try {
      const res = await regenerateJobApi(activeJob.id, {
        role_title: editTitle.trim() || activeJob.title,
        additional_instructions: additionalInstructions.trim() || undefined,
      })
      setActiveJob(res.job)
      setCurrentVersion(res.version)
      setQuality(res.quality_evaluation)
      syncEditorFromJob(res.job)
      const versionList = await listJobVersionsApi(res.job.id)
      setVersions(versionList)
      setStatusMessage(`Regenerated immutable v${res.version.version_number}.`)
    } catch {
      setError('Regeneration failed.')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold text-slate-900">AI Job Editor</h1>
          <p className="text-sm text-slate-600">
            Generate grounded, provenance-checked job drafts, inspect deterministic
            quality scores, and manage immutable versions. Publishing to Indeed remains
            disabled in Phase 7.
          </p>
        </div>
        {activeJob && (
          <div className="flex items-center gap-2">
            <span className="rounded-full bg-slate-100 px-3 py-1 text-xs font-medium text-slate-800">
              Status: {activeJob.status}
            </span>
            <span className="rounded-full bg-indigo-50 px-3 py-1 text-xs font-medium text-indigo-700">
              v{activeJob.current_version_number}
            </span>
          </div>
        )}
      </div>

      {error && (
        <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
          {error}
        </div>
      )}
      {statusMessage && (
        <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-700">
          {statusMessage}
        </div>
      )}

      {duplicates.length > 0 && (
        <div className="rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-800">
          Potential duplicate jobs found in this company:{' '}
          {duplicates.map((d) => `${d.title} (${Math.round(d.similarity * 100)}%)`).join(', ')}
        </div>
      )}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <form
          onSubmit={handleGenerate}
          className="space-y-4 rounded-xl border border-slate-200 bg-white p-5 lg:col-span-5"
        >
          <h2 className="text-base font-semibold text-slate-900">
            1. Generation Parameters
          </h2>

          <div>
            <label className="block text-xs font-medium text-slate-700">
              Client Company
            </label>
            <select
              aria-label="Client Company"
              value={companyId}
              onChange={(e) => setCompanyId(e.target.value)}
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            >
              {companies.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.legal_name} ({c.country_code})
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-700">
              Role Title
            </label>
            <input
              aria-label="Role Title"
              type="text"
              required
              placeholder="e.g. Senior Backend Engineer"
              value={roleTitle}
              onChange={(e) => setRoleTitle(e.target.value)}
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-medium text-slate-700">
                Employment Type
              </label>
              <select
                aria-label="Employment Type"
                value={employmentType}
                onChange={(e) => setEmploymentType(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              >
                <option value="FULL_TIME">FULL_TIME</option>
                <option value="PART_TIME">PART_TIME</option>
                <option value="CONTRACT">CONTRACT</option>
                <option value="INTERNSHIP">INTERNSHIP</option>
              </select>
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700">
                Workplace Type
              </label>
              <select
                aria-label="Workplace Type"
                value={workplaceType}
                onChange={(e) => setWorkplaceType(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              >
                <option value="ONSITE">ONSITE</option>
                <option value="HYBRID">HYBRID</option>
                <option value="REMOTE">REMOTE</option>
              </select>
            </div>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-medium text-slate-700">
                Department
              </label>
              <input
                type="text"
                value={department}
                onChange={(e) => setDepartment(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700">
                Seniority
              </label>
              <input
                type="text"
                value={seniorityLevel}
                onChange={(e) => setSeniorityLevel(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-700">
              Location (optional override)
            </label>
            <input
              type="text"
              placeholder="e.g. London, UK"
              value={location}
              onChange={(e) => setLocation(e.target.value)}
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-700">
              Verified Skills (comma-separated)
            </label>
            <input
              type="text"
              value={skillsText}
              onChange={(e) => setSkillsText(e.target.value)}
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
          </div>

          <div className="grid grid-cols-3 gap-2">
            <div>
              <label className="block text-xs font-medium text-slate-700">
                Salary Min
              </label>
              <input
                type="number"
                value={salaryMin}
                onChange={(e) => setSalaryMin(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700">
                Salary Max
              </label>
              <input
                type="number"
                value={salaryMax}
                onChange={(e) => setSalaryMax(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700">
                Currency
              </label>
              <input
                type="text"
                value={salaryCurrency}
                onChange={(e) => setSalaryCurrency(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-700">
              Verified Benefits (comma-separated, optional)
            </label>
            <input
              type="text"
              placeholder="Health Insurance, 401k"
              value={benefitsText}
              onChange={(e) => setBenefitsText(e.target.value)}
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-700">
              Additional Instructions
            </label>
            <textarea
              rows={2}
              value={additionalInstructions}
              onChange={(e) => setAdditionalInstructions(e.target.value)}
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
          </div>

          <button
            type="submit"
            disabled={loading}
            className="w-full rounded-lg bg-indigo-600 px-4 py-2.5 text-sm font-medium text-white hover:bg-indigo-700 disabled:opacity-50"
          >
            {loading ? 'Generating...' : 'Generate AI Job Draft'}
          </button>
        </form>

        <div className="space-y-6 lg:col-span-7">
          <div className="rounded-xl border border-slate-200 bg-white p-5 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-base font-semibold text-slate-900">
                2. Structured Job Editor
              </h2>
              {activeJob && (
                <div className="flex flex-wrap gap-2">
                  <button
                    type="button"
                    disabled={loading}
                    onClick={handleSaveManualEdit}
                    className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
                  >
                    Save Manual Version
                  </button>
                  <button
                    type="button"
                    disabled={loading}
                    onClick={handleValidate}
                    className="rounded-lg border border-emerald-300 bg-emerald-50 px-3 py-1.5 text-xs font-medium text-emerald-700 hover:bg-emerald-100"
                  >
                    Validate Job
                  </button>
                  <button
                    type="button"
                    disabled={loading}
                    onClick={handleRegenerate}
                    className="rounded-lg border border-indigo-300 bg-indigo-50 px-3 py-1.5 text-xs font-medium text-indigo-700 hover:bg-indigo-100"
                  >
                    Regenerate
                  </button>
                </div>
              )}
            </div>

            {!activeJob ? (
              <p className="text-sm text-slate-500">
                Generate a job draft on the left to inspect, edit, validate, and score it.
              </p>
            ) : (
              <div className="space-y-3">
                <div>
                  <label className="block text-xs font-medium text-slate-700">
                    Title
                  </label>
                  <input
                    type="text"
                    value={editTitle}
                    onChange={(e) => setEditTitle(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-700">
                    Summary
                  </label>
                  <textarea
                    rows={4}
                    value={editSummary}
                    onChange={(e) => setEditSummary(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-700">
                    Responsibilities (one per line)
                  </label>
                  <textarea
                    rows={4}
                    value={editResponsibilities}
                    onChange={(e) => setEditResponsibilities(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-700">
                    Required Qualifications (one per line)
                  </label>
                  <textarea
                    rows={3}
                    value={editQualifications}
                    onChange={(e) => setEditQualifications(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>
                <div className="flex flex-wrap gap-1.5">
                  {activeJob.structured_data.skills.map((skill) => (
                    <span
                      key={skill}
                      className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs text-slate-700"
                    >
                      {skill}
                    </span>
                  ))}
                </div>
              </div>
            )}
          </div>

          {quality && (
            <div className="rounded-xl border border-slate-200 bg-white p-5 space-y-3">
              <div className="flex items-center justify-between">
                <h2 className="text-base font-semibold text-slate-900">
                  3. Quality Score & Validation
                </h2>
                <span className="rounded-full bg-indigo-600 px-3 py-1 text-sm font-semibold text-white">
                  {quality.overall_score} / 100
                </span>
              </div>
              <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
                {Object.entries(quality.criterion_scores).map(([key, val]) => (
                  <div key={key} className="rounded-lg bg-slate-50 p-2.5">
                    <div className="text-[11px] uppercase text-slate-500">
                      {key.replace(/_/g, ' ')}
                    </div>
                    <div className="text-sm font-semibold text-slate-900">{val}</div>
                  </div>
                ))}
              </div>
              {quality.improvement_suggestions.length > 0 && (
                <ul className="list-disc pl-5 text-xs text-slate-600 space-y-1">
                  {quality.improvement_suggestions.map((s) => (
                    <li key={s}>{s}</li>
                  ))}
                </ul>
              )}
              {currentVersion?.validation_result && (
                <div className="text-xs text-slate-600">
                  Validation:{' '}
                  <span className="font-medium">
                    {currentVersion.validation_result.is_valid ? 'PASSED' : 'ISSUES FOUND'}
                  </span>{' '}
                  ({currentVersion.validation_result.errors.length} errors,{' '}
                  {currentVersion.validation_result.warnings.length} warnings)
                </div>
              )}
            </div>
          )}

          {versions.length > 0 && (
            <div className="rounded-xl border border-slate-200 bg-white p-5 space-y-2">
              <h2 className="text-base font-semibold text-slate-900">
                4. Immutable Version History
              </h2>
              <div className="divide-y divide-slate-100">
                {versions.map((v) => (
                  <div
                    key={v.id}
                    className="flex items-center justify-between py-2 text-xs text-slate-700"
                  >
                    <span>
                      Version v{v.version_number} · Prompt {v.prompt_version}
                    </span>
                    <span>Quality: {v.quality_score}/100</span>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
