import { ADMIN_ID, INSTRUCTOR_ID, createCourse, createSection, createStudent, enroll, ok, slot } from './support/api'
import { expect, login, test } from './support/fixtures'
import type { Page } from '@playwright/test'

/**
 * T83 / PB-23: every page of the three roles at 360 x 800 (the `mobile-chromium` project only). On each page:
 *  - the page itself must not scroll sideways,
 *  - every button, link and field must be on screen (not cut off at the right edge) unless it sits inside a block that
 *    scrolls on purpose, like a wide table.
 * The journeys in the other specs also run in this project, so forms and dialogs are used at phone width too.
 */
test.skip(({ viewport }) => (viewport?.width ?? 1024) > 400, 'phone width only')

async function overflow(page: Page) {
  // The screen width of the project, not window.innerWidth: Chromium's phone mode widens innerWidth to fit wide content.
  const screenWidth = page.viewportSize()?.width ?? 360
  return page.evaluate((width) => {
    const scrollsSideways = document.documentElement.scrollWidth > width + 1
    const clipped: string[] = []
    const sideScroll: string[] = []
    const visible = (el: Element) => {
      const r = el.getBoundingClientRect()
      const st = getComputedStyle(el)
      return r.width > 0 && r.height > 0 && st.visibility !== 'hidden' && st.display !== 'none'
    }
    const insideScroller = (el: Element) => {
      for (let p = el.parentElement; p && p !== document.body; p = p.parentElement) {
        const ox = getComputedStyle(p).overflowX
        if ((ox === 'auto' || ox === 'scroll') && p.scrollWidth > p.clientWidth) return true
      }
      return false
    }
    for (const el of Array.from(document.querySelectorAll('main a, main button, main input, main select, main textarea, header a, header button'))) {
      if (!visible(el) || el.closest('.sr-only')) continue
      const r = el.getBoundingClientRect()
      if (insideScroller(el)) {
        if (r.right > width + 1) sideScroll.push(`${el.tagName.toLowerCase()} "${(el.getAttribute('aria-label') ?? el.textContent ?? '').trim().replace(/\s+/g, ' ').slice(0, 40)}"`)
        continue
      }
      if (r.right > width + 1 || r.left < -1) {
        const name = (el.getAttribute('aria-label') ?? el.textContent ?? el.tagName).trim().replace(/\s+/g, ' ').slice(0, 40)
        clipped.push(`${el.tagName.toLowerCase()} "${name}" ${Math.round(r.left)}..${Math.round(r.right)}`)
      }
    }
    return { scrollsSideways, scrollWidth: document.documentElement.scrollWidth, width, clipped, sideScroll }
  }, screenWidth)
}

async function visitEveryPage(page: Page, area: 'Student' | 'Instructor' | 'Admin') {
  await page.getByRole('button', { name: 'Open menu' }).click()
  const nav = page.getByRole('navigation', { name: `${area} navigation` })
  const labels = (await nav.getByRole('link').allTextContents()).map((t) => t.trim())
  await page.keyboard.press('Escape')
  expect(labels.length).toBeGreaterThan(3)

  const problems: string[] = []
  for (const label of labels) {
    await page.getByRole('button', { name: 'Open menu' }).click()
    await page.getByRole('navigation', { name: `${area} navigation` }).getByRole('link', { name: label, exact: true }).click()
    await expect(page.getByRole('main').getByRole('heading', { level: 1 })).toBeVisible()
    await page.waitForLoadState('networkidle')
    await test.info().attach(`${area} - ${label}`, { body: await page.screenshot({ fullPage: true }), contentType: 'image/png' })
    const r = await overflow(page)
    if (r.scrollsSideways) problems.push(`${area} > ${label}: page is ${r.scrollWidth}px wide in a ${r.width}px screen`)
    for (const c of r.clipped) problems.push(`${area} > ${label}: ${c}`)
    for (const c of r.sideScroll) test.info().annotations.push({ type: 'side-scroll', description: `${area} > ${label}: ${c}` })
  }
  expect(problems, problems.join('\n')).toEqual([])
}

test.describe('Phone layout, 360 x 800', () => {
  test('the checker itself: flags a page that scrolls sideways and a control that is cut off', async ({ page }) => {
    await page.goto('/login')
    await page.evaluate(() => {
      document.body.insertAdjacentHTML('beforeend', '<main><button style="position:absolute;left:300px;width:120px">Cut off</button></main>')
    })
    const r = await overflow(page)
    expect(r.scrollsSideways).toBe(true)
    expect(r.clipped.join()).toContain('Cut off')
  })

  test('student: every page fits, with data on it', async ({ page, admin, run }, testInfo) => {
    test.slow()
    const course = await createCourse(admin, run, 'E2E Mobile')
    const section = await createSection(admin, run, course, slot(testInfo, 3), { roomIndex: 2 })
    const student = await createStudent(admin, run)
    await enroll(student, section.id)
    await ok(
      admin.post('/api/admin/finance/charges', {
        data: { universityId: student.universityId, termId: run.termId, paymentTypeId: run.paymentTypeId, title: 'E2E mobile fee', amount: 150, dueDate: '2030-01-15' },
      }),
      'charge',
    )
    await login(page, student.universityId)
    await visitEveryPage(page, 'Student')
  })

  test('instructor: every page fits', async ({ page }) => {
    test.slow()
    await login(page, INSTRUCTOR_ID)
    await visitEveryPage(page, 'Instructor')
  })

  test('admin: every page fits', async ({ page }) => {
    test.slow()
    await login(page, ADMIN_ID)
    await visitEveryPage(page, 'Admin')
  })

  test('admin: the create dialogs fit and can be reached and closed', async ({ page }) => {
    await login(page, ADMIN_ID)
    const problems: string[] = []
    for (const [nav, button] of [
      ['Terms', /New term|Add term|Create term/],
      ['Users', /New user|Add user|Create user/],
      ['Courses', /New course|Add course|Create course/],
      ['Sections', /New section|Add section|Create section/],
    ] as const) {
      await page.getByRole('button', { name: 'Open menu' }).click()
      await page.getByRole('navigation', { name: 'Admin navigation' }).getByRole('link', { name: nav, exact: true }).click()
      await page.getByRole('button', { name: button }).first().click()
      const dialog = page.getByRole('dialog')
      await expect(dialog).toBeVisible()
      const box = await dialog.boundingBox()
      if (!box || box.x < -1 || box.x + box.width > 361) problems.push(`${nav}: dialog is outside the screen (${JSON.stringify(box)})`)
      // The footer buttons must be reachable: scroll the dialog to the end and check Cancel is on screen.
      const cancel = dialog.getByRole('button', { name: 'Cancel' })
      await cancel.scrollIntoViewIfNeeded()
      const cb = await cancel.boundingBox()
      if (!cb || cb.x < 0 || cb.x + cb.width > 361 || cb.y < 0 || cb.y + cb.height > 800) problems.push(`${nav}: Cancel is not on screen (${JSON.stringify(cb)})`)
      await cancel.click()
      await expect(dialog).toBeHidden()
    }
    expect(problems, problems.join('\n')).toEqual([])
  })
})
