package za.co.antsprojectshub.lottotracker

import android.content.Context
import androidx.work.ExistingPeriodicWorkPolicy
import androidx.work.PeriodicWorkRequest
import androidx.work.WorkManager
import androidx.work.Worker
import androidx.work.WorkerParameters
import java.util.concurrent.TimeUnit

/** The evening job (LOTTO-0106 §4.6): import the inbox, then post whatever
 *  android_entry.evening() returns. WorkManager may run it late; accepted. */
class EveningWorker(context: Context, params: WorkerParameters) : Worker(context, params) {
    override fun doWork(): Result {
        // First, so no failure below leaves the next run to drift.
        anchorNext(applicationContext)
        // A failed import is logged there; the tickets already held are checked.
        SmsReader.importNew(applicationContext)
        // null: Python takes today from its own clock.
        val notices = Py.entry(applicationContext)
            .callAttr("evening", null, Notices.canShow(applicationContext))
            .asList().map { it.toString() }
        Notices.post(applicationContext, notices)
        return Result.success()
    }

    companion object {
        /** Off the main thread: it asks Python for the first delay. KEEP leaves
         *  an existing schedule alone: an open while tonight's run is late
         *  would otherwise move it to tomorrow. */
        fun schedule(context: Context) = enqueue(
            context, ExistingPeriodicWorkPolicy.KEEP,
            daily().setInitialDelay(untilEvening(context), TimeUnit.MILLISECONDS))

        /** Set the next run to the next evening. WorkManager counts a period
         *  from the run before, so a late run would make every later one late.
         *  UPDATE leaves the run under way alone and applies to the next. */
        private fun anchorNext(context: Context) = enqueue(
            context, ExistingPeriodicWorkPolicy.UPDATE,
            daily().setNextScheduleTimeOverride(
                System.currentTimeMillis() + untilEvening(context)))

        private fun untilEvening(context: Context): Long =
            Py.entry(context).callAttr("next_evening_ms").toLong()

        private fun daily() = PeriodicWorkRequest.Builder(
            EveningWorker::class.java, 24, TimeUnit.HOURS)

        private fun enqueue(context: Context, policy: ExistingPeriodicWorkPolicy,
                            request: PeriodicWorkRequest.Builder) {
            WorkManager.getInstance(context).enqueueUniquePeriodicWork(
                "evening", policy, request.build())
        }
    }
}
