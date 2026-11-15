import type { APIRequestContext } from '@playwright/test'
import { apiAs, createCourse, createSection, createStudent, enroll, ok, slot, type RunInfo } from './support/api'
import { expect, login, openNav, test } from './support/fixtures'

/**
 * T82 / PB-07: swap and drop need the add/drop window, but every other spec runs while the enrollment window is open.
 * This spec makes its own term (enrollment over, add/drop open) and makes it the current one, so it runs in its own
 * projects, one browser at a time, after the main projects (see playwright.config.ts).
 */
test.describe.configure({ mode: 'serial' })

test.describe('Swap and drop in the add/drop window (§3 Student, rules E1, E8, E9)', () => {
  let term: RunInfo

  test.beforeAll(async ({ run }) => {
    const admin: APIRequestContext = await apiAs(1001)
    const day = 86_400_000
    const now = Date.now()
    const utc = (ms: number) => new Date(ms).toISOString()
    const date = (ms: number) => utc(ms).slice(0, 10)
    const made = await ok<{ id: number; name: string }>(
      admin.post('/api/admin/terms', {
        data: {
          name: `E2E add/drop ${utc(now).slice(0, 19).replace('T', ' ')} ${Math.random().toString(36).slice(2, 6)}`,
          startDate: date(now - 40 * day),
          endDate: date(now + 90 * day),
          enrollStart: utc(now - 14 * day),
          enrollEnd: utc(now - 7 * day),
          addDropStart: utc(now - 7 * day),
          addDropEnd: utc(now + 14 * day),
          isCurrent: true,
        },
      }),
      'create add/drop term',
    )
    term = { ...run, termId: made.id, termName: made.name }
    await admin.dispose()
  })

  test('swap: a cart section replaces the enrolled one and the seats follow', async ({ page, admin }, testInfo) => {
    const course = await createCourse(admin, term, 'E2E Swap')
    const a = await createSection(admin, term, course, slot(testInfo, 0), { code: 'A', roomIndex: 0, capacity: 5 })
    const b = await createSection(admin, term, course, slot(testInfo, 1), { code: 'B', roomIndex: 0, capacity: 5 })
    const student = await createStudent(admin, term)
    await enroll(student, a.id)
    const api = await apiAs(student.universityId)
    await ok(api.post('/api/cart', { data: { sectionId: b.id } }), 'add to cart')
    await api.dispose()

    await login(page, student.universityId)
    await openNav(page, 'Student', 'Cart')
    await expect(page.getByRole('list', { name: 'Enrolled sections' })).toContainText(`${course.code} A`)
    await page.getByRole('button', { name: `Swap into ${course.code} B` }).click()
    const dialog = page.getByRole('dialog', { name: `Swap into ${course.code} B` })
    await expect(dialog.getByRole('radio')).toBeChecked() // the other section of the same course is chosen already
    await dialog.getByRole('button', { name: 'Swap' }).click()

    await expect(page.getByText(`Swapped ${course.code} A for ${course.code} B.`)).toBeVisible()
    const enrolled = page.getByRole('list', { name: 'Enrolled sections' })
    await expect(enrolled).toContainText(`${course.code} B`)
    await expect(enrolled).not.toContainText(`${course.code} A`)

    // The seat A gave up is free again and B took one.
    await openNav(page, 'Student', 'Course catalog')
    await page.getByRole('searchbox', { name: 'Search' }).fill(course.code)
    await page.getByRole('link', { name: `${course.code} ${course.name}` }).click()
    const sections = page.getByRole('list').filter({ hasText: 'Section A' })
    await expect(sections).toContainText('Section A5 of 5 seats left')
    await expect(sections).toContainText('Section B4 of 5 seats left')
  })

  test('drop: the confirmation dialog drops the course and the seat goes back to the section', async ({ page, admin }, testInfo) => {
    const course = await createCourse(admin, term, 'E2E Drop')
    const section = await createSection(admin, term, course, slot(testInfo, 2), { roomIndex: 1, capacity: 5 })
    const student = await createStudent(admin, term)
    await enroll(student, section.id)

    await login(page, student.universityId)
    await openNav(page, 'Student', 'Cart')
    await page.getByRole('button', { name: `Drop ${course.code} A` }).click()
    const dialog = page.getByRole('dialog', { name: `Drop ${course.code} A?` })

    // Cancel keeps the course.
    await dialog.getByRole('button', { name: 'Cancel' }).click()
    await expect(page.getByRole('list', { name: 'Enrolled sections' })).toContainText(`${course.code} A`)

    await page.getByRole('button', { name: `Drop ${course.code} A` }).click()
    await page.getByRole('dialog', { name: `Drop ${course.code} A?` }).getByRole('button', { name: 'Drop course' }).click()
    await expect(page.getByText(`Dropped ${course.code} A. Your seat went back to the section.`)).toBeVisible()
    await expect(page.getByText('No courses yet')).toBeVisible()

    // Seat is back: 5 of 5 free, and the student can add the section again.
    await openNav(page, 'Student', 'Course catalog')
    await page.getByRole('searchbox', { name: 'Search' }).fill(course.code)
    await page.getByRole('link', { name: `${course.code} ${course.name}` }).click()
    await expect(page.getByText('5 of 5 seats left')).toBeVisible()
    await expect(page.getByRole('button', { name: `Add ${course.code} A to cart` })).toBeEnabled()
  })
})
