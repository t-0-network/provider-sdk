using Microsoft.Extensions.Hosting;

namespace MyProvider.Services;

/// <summary>
/// Base class for periodic quote publishing as an ASP.NET Core hosted service.
/// Subclass and override <see cref="PublishQuotesAsync"/> with your publishing logic.
/// </summary>
/// <param name="interval">How often to publish quotes (recommended: 5 seconds).</param>
/// <param name="lifetime">Tells when the server has started.</param>
public abstract class QuotePublisherService(TimeSpan interval, IHostApplicationLifetime lifetime) : BackgroundService
{
    /// <summary>How often quotes are published.</summary>
    protected TimeSpan Interval { get; } = interval;

    /// <summary>QUOTE_PUBLISHING_INTERVAL in milliseconds, or 5 seconds when it is unset or not positive.</summary>
    protected static TimeSpan ConfiguredInterval =>
        TimeSpan.FromMilliseconds(int.TryParse(Environment.GetEnvironmentVariable("QUOTE_PUBLISHING_INTERVAL"), out var ms) && ms > 0 ? ms : 5000);

    protected override async Task ExecuteAsync(CancellationToken stoppingToken)
    {
        try
        {
            // The first publish waits for the server to bind. Then one runs on every tick.
            var started = new TaskCompletionSource(TaskCreationOptions.RunContinuationsAsynchronously);
            using var registration = lifetime.ApplicationStarted.Register(started.SetResult);
            await started.Task.WaitAsync(stoppingToken);
            using var timer = new PeriodicTimer(Interval);
            do
            {
                try
                {
                    await PublishQuotesAsync(stoppingToken);
                }
                catch (Exception ex)
                {
                    OnError(ex);
                }
            }
            while (await timer.WaitForNextTickAsync(stoppingToken));
        }
        catch (OperationCanceledException) when (stoppingToken.IsCancellationRequested)
        {
            // Stopping, or the server never started. Neither is a failure of this service.
        }
    }

    /// <summary>
    /// Implement this method to publish quotes to the T-0 Network.
    /// Called once the server has started, then at the configured interval.
    /// </summary>
    protected abstract Task PublishQuotesAsync(CancellationToken cancellationToken);

    /// <summary>
    /// Called when <see cref="PublishQuotesAsync"/> throws an exception.
    /// Override to customize error handling (default: writes to stderr).
    /// </summary>
    protected virtual void OnError(Exception ex)
        => Console.Error.WriteLine($"Error publishing quotes: {ex.Message}");
}
