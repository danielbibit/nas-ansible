from grafana_foundation_sdk.cog.encoder import JSONEncoder
from grafana_foundation_sdk.builders import (
    dashboard,
    prometheus,
    stat,
    gauge,
    timeseries,
    table,
    common as common_builder
)
from grafana_foundation_sdk.models import (
    common,
    units,
    prometheus as prometheus_models,
    dashboard as dashboard_model
)

time_series_min_step = '1m'

HOST = 'instance=~"$host"'
CPUS = f'scalar(windows_cpu_logical_processor{{{HOST}}})'
USED_MEMORY = f'(windows_memory_physical_total_bytes{{{HOST}}} - windows_memory_available_bytes{{{HOST}}})'
# Drive letters only, the unlettered EFI and recovery partitions are left out
VOLUMES = f'{HOST}, volume=~"[A-Z]:"'
NICS = f'{HOST}, nic!~"Software Loopback.*|Bluetooth.*|Hyper-V.*|Tailscale.*|WAN Miniport.*|isatap.*|Teredo.*"'
# Running time of each engine summed over processes, the busiest engine of each type is
# what Task Manager shows
GPU_ENGINES = (
    f'max by (instance, luid, device_id, engtype) (sum by (instance, luid, device_id, phys, eng, engtype) '
    f'(rate(windows_gpu_engine_time_seconds_total{{{HOST}}}[$__rate_interval]))) * 100'
)
# Info series are reduced to the labels used, so a change to the target labels cannot duplicate them
GPU_NAME = f'* on(instance, luid, device_id) group_left(name) group by (instance, luid, device_id, name) (windows_gpu_info{{{HOST}}})'

# One query with a column label per metric, pivoted into a table by groupingToMatrix,
# merging one query per metric left each volume split over several rows.
# The volume label is appended to the drive letter, e.g. "D: Daniel".
VOLUME_COLUMNS = {
    'Size': f'windows_logical_disk_size_bytes{{{VOLUMES}}}',
    'Available': f'windows_logical_disk_free_bytes{{{VOLUMES}}}',
    'Used': f'100 * (1 - windows_logical_disk_free_bytes{{{VOLUMES}}} / windows_logical_disk_size_bytes{{{VOLUMES}}})',
}
VOLUME_TABLE = ' or '.join(
    f'label_replace(max by (volume) (label_join({expr} '
    f'* on(instance, volume) group_left(volume_name) group by (instance, volume, volume_name) (windows_logical_disk_info{{{VOLUMES}}}), '
    f'"volume", " ", "volume", "volume_name")), "column", "{name}", "", "")'
    for name, expr in VOLUME_COLUMNS.items()
)


def thresholds(*steps):
    return dashboard.ThresholdsConfig().mode(dashboard_model.ThresholdsMode.ABSOLUTE).steps([
        dashboard_model.Threshold(value, color) for value, color in steps
    ])


def query(expr, legend=None):
    target = prometheus.Dataquery().expr(expr).interval(time_series_min_step)
    return target.legend_format(legend) if legend else target


def instant(expr, legend=None):
    target = prometheus.Dataquery().expr(expr).instant()
    return target.legend_format(legend) if legend else target


def instant_table(expr):
    return (
        prometheus.Dataquery()
        .expr(expr)
        .format(prometheus_models.PromQueryFormat.TABLE)
        .instant()
    )


def stacked():
    return common_builder.StackingConfig().mode(common.StackingMode.NORMAL)


builder = (
    dashboard.Dashboard('Windows Stats - nas')
    .uid('windows_nas')
    .tooltip(common.TooltipDisplayMode.SINGLE)

    .with_variable(
        dashboard.QueryVariable('host')
        .label('host')
        .query('label_values(windows_os_info, instance)')
        .refresh(dashboard_model.VariableRefresh.ON_TIME_RANGE_CHANGED)
        .sort(dashboard_model.VariableSort.ALPHABETICAL_ASC)
        .include_all(False)
    )

    # === Overview ===
    .with_row(dashboard.Row('Overview'))

    .with_panel(
        stat.Panel()
        .title('OS')
        .with_target(instant(f'windows_os_info{{{HOST}}}', '{{product}} {{build_number}}'))
        .text_mode(common.BigValueTextMode.NAME)
        .color_scheme(
            dashboard.FieldColor()
            .mode(dashboard_model.FieldColorModeId.FIXED)
            .fixed_color('blue')
        )
        .graph_mode(common.BigValueGraphMode.NONE)
        .height(4)
        .span(4)
    )

    .with_panel(
        stat.Panel()
        .title('Uptime')
        .with_target(instant(f'time() - windows_system_boot_time_timestamp{{{HOST}}}'))
        .graph_mode(common.BigValueGraphMode.NONE)
        .color_scheme(
            dashboard.FieldColor()
            .mode(dashboard_model.FieldColorModeId.FIXED)
            .fixed_color('green')
        )
        .unit('dtdhms')
        .height(4)
        .span(3)
    )

    .with_panel(
        gauge.Panel()
        .title('CPU Usage')
        .with_target(instant(f'100 * (1 - avg(rate(windows_cpu_time_seconds_total{{mode="idle", {HOST}}}[5m])))'))
        .thresholds(thresholds((0, 'green'), (70, 'yellow'), (90, 'red')))
        .unit('percent')
        .min(0.0)
        .max(100.0)
        .height(4)
        .span(3)
    )

    .with_panel(
        gauge.Panel()
        .title('Memory Usage')
        .description('Standby cache is counted as available, Windows releases it under pressure')
        .with_target(instant(f'100 * {USED_MEMORY} / windows_memory_physical_total_bytes{{{HOST}}}'))
        .thresholds(thresholds((0, 'green'), (80, 'yellow'), (90, 'red')))
        .unit('percent')
        .min(0.0)
        .max(100.0)
        .height(4)
        .span(3)
    )

    .with_panel(
        gauge.Panel()
        .title('GPU Usage')
        .description('Busiest engine of the busiest GPU, like Task Manager')
        .with_target(instant(
            f'max(sum by (instance, luid, device_id, phys, eng) '
            f'(rate(windows_gpu_engine_time_seconds_total{{{HOST}}}[5m]))) * 100'
        ))
        .thresholds(thresholds((0, 'green'), (70, 'yellow'), (90, 'red')))
        .unit('percent')
        .min(0.0)
        .max(100.0)
        .height(4)
        .span(3)
    )

    .with_panel(
        stat.Panel()
        .title('C: Free')
        .with_target(instant(f'windows_logical_disk_free_bytes{{volume="C:", {HOST}}}'))
        .thresholds(thresholds((0, 'red'), (20 * 1024 ** 3, 'yellow'), (50 * 1024 ** 3, 'green')))
        .unit('bytes')
        .graph_mode(common.BigValueGraphMode.NONE)
        .height(4)
        .span(3)
    )

    .with_panel(
        stat.Panel()
        .title('GPU Temp')
        .with_target(instant(f'max(windows_gpu_temperature_celsius{{{HOST}}})'))
        .thresholds(thresholds((0, 'green'), (75, 'yellow'), (85, 'red')))
        .unit(units.Celsius)
        .graph_mode(common.BigValueGraphMode.NONE)
        .height(4)
        .span(2)
    )

    .with_panel(
        stat.Panel()
        .title('Stopped Services')
        .description('Services set to start automatically that are not running, listed in the System row')
        .with_target(instant(
            f'count(windows_service_start_mode{{start_mode="auto", {HOST}}} == 1 '
            f'unless on(instance, service) windows_service_state{{state="running", {HOST}}} == 1) or vector(0)'
        ))
        .thresholds(thresholds((0, 'green'), (1, 'yellow')))
        .color_mode(common.BigValueColorMode.BACKGROUND)
        .graph_mode(common.BigValueGraphMode.NONE)
        .height(4)
        .span(3)
    )

    # === CPU ===
    .with_row(dashboard.Row('CPU'))

    .with_panel(
        timeseries.Panel()
        .title('CPU Usage by Mode')
        .description('privileged is kernel time, dpc and interrupt are time spent servicing drivers')
        .with_target(query(
            f'sum by (mode) (rate(windows_cpu_time_seconds_total{{mode!="idle", {HOST}}}[$__rate_interval])) * 100 / {CPUS}',
            '{{mode}}'
        ))
        .stacking(stacked())
        .fill_opacity(30)
        .unit('percent')
        .min(0.0)
        .max(100.0)
        .height(9)
        .span(12)
    )

    .with_panel(
        timeseries.Panel()
        .title('Processor Queue per CPU')
        .description('Threads ready to run but waiting for a CPU, divided by the number of CPUs, above 1 means tasks are waiting')
        .with_target(query(f'windows_system_processor_queue_length{{{HOST}}} / {CPUS}', 'queue'))
        .decimals(2)
        .min(0.0)
        .height(9)
        .span(6)
    )

    .with_panel(
        timeseries.Panel()
        .title('CPU Frequency')
        .with_target(query(f'avg(windows_cpu_core_frequency_hertz{{{HOST}}})', 'average'))
        .with_target(query(f'max(windows_cpu_core_frequency_hertz{{{HOST}}})', 'max'))
        .unit('hertz')
        .min(0.0)
        .height(9)
        .span(6)
    )

    # === Memory ===
    .with_row(dashboard.Row('Memory'))

    .with_panel(
        timeseries.Panel()
        .title('Memory')
        .description('Available includes standby cache that can be reclaimed')
        .with_target(query(USED_MEMORY, 'used'))
        .with_target(query(f'windows_memory_available_bytes{{{HOST}}}', 'available'))
        .stacking(stacked())
        .fill_opacity(30)
        .unit('bytes')
        .min(0.0)
        .height(9)
        .span(12)
    )

    .with_panel(
        timeseries.Panel()
        .title('Committed Memory')
        .description('Memory promised to processes, reaching the limit means allocations fail or the page file grows')
        .with_target(query(f'windows_memory_committed_bytes{{{HOST}}}', 'committed'))
        .with_target(query(f'windows_memory_commit_limit_bytes{{{HOST}}}', 'limit'))
        .unit('bytes')
        .min(0.0)
        .height(9)
        .span(6)
    )

    .with_panel(
        timeseries.Panel()
        .title('Paging')
        .description('Pages read from and written to the page file, sustained reads mean memory is short')
        .with_target(query(f'rate(windows_memory_swap_page_reads_total{{{HOST}}}[$__rate_interval])', 'reads'))
        .with_target(query(f'rate(windows_memory_swap_page_writes_total{{{HOST}}}[$__rate_interval])', 'writes'))
        .unit('iops')
        .min(0.0)
        .height(9)
        .span(6)
    )

    # === GPU ===
    .with_row(dashboard.Row('GPU'))

    .with_panel(
        timeseries.Panel()
        .title('GPU Usage by Engine')
        .description('Needs the gpu collector, sensors need WDDM 2.4 and driver support')
        .with_target(query(f'{GPU_ENGINES} {GPU_NAME}', '{{name}} {{engtype}}'))
        .unit('percent')
        .min(0.0)
        .max(100.0)
        .height(9)
        .span(12)
    )

    .with_panel(
        timeseries.Panel()
        .title('GPU Memory')
        .description('Dedicated is the card memory, shared is system memory used by the GPU')
        .with_target(query(
            f'sum by (instance, luid, device_id) (windows_gpu_adapter_memory_dedicated_bytes{{{HOST}}}) {GPU_NAME}',
            '{{name}} dedicated'
        ))
        .with_target(query(
            f'sum by (instance, luid, device_id) (windows_gpu_adapter_memory_shared_bytes{{{HOST}}}) {GPU_NAME}',
            '{{name}} shared'
        ))
        .with_target(query(
            f'windows_gpu_dedicated_video_memory_size_bytes{{{HOST}}} {GPU_NAME}',
            '{{name}} dedicated total'
        ))
        .unit('bytes')
        .min(0.0)
        .height(9)
        .span(12)
    )

    .with_panel(
        timeseries.Panel()
        .title('GPU Temperature')
        .with_target(query(f'windows_gpu_temperature_celsius{{{HOST}}} {GPU_NAME}', '{{name}}'))
        .with_target(query(f'windows_gpu_temperature_warning_celsius{{{HOST}}} {GPU_NAME}', '{{name}} throttle'))
        .unit(units.Celsius)
        .height(8)
        .span(6)
    )

    .with_panel(
        timeseries.Panel()
        .title('GPU Power')
        .description('Power draw as a share of the card TDP')
        .with_target(query(f'windows_gpu_power_usage_ratio{{{HOST}}} * 100 {GPU_NAME}', '{{name}}'))
        .unit('percent')
        .min(0.0)
        .height(8)
        .span(6)
    )

    .with_panel(
        timeseries.Panel()
        .title('GPU Clocks')
        .with_target(query(f'windows_gpu_engine_frequency_hertz{{{HOST}}} {GPU_NAME}', '{{name}} engine {{eng}}'))
        .with_target(query(f'windows_gpu_memory_frequency_hertz{{{HOST}}} {GPU_NAME}', '{{name}} memory'))
        .unit('hertz')
        .min(0.0)
        .height(8)
        .span(6)
    )

    .with_panel(
        timeseries.Panel()
        .title('GPU Fan')
        .with_target(query(f'windows_gpu_fan_speed_rpm{{{HOST}}} {GPU_NAME}', '{{name}}'))
        .unit('rotrpm')
        .min(0.0)
        .height(8)
        .span(6)
    )

    # === Disks ===
    .with_row(dashboard.Row('Disks'))

    .with_panel(
        timeseries.Panel()
        .title('Disk Utilisation')
        .description('Share of time the disk was busy, volumes on each disk are in the Volumes table')
        .with_target(query(
            f'clamp_min(100 * (1 - rate(windows_physical_disk_idle_seconds_total{{{HOST}}}[$__rate_interval])), 0)',
            'disk {{disk}}'
        ))
        .unit('percent')
        .min(0.0)
        .max(100.0)
        .height(9)
        .span(12)
    )

    .with_panel(
        timeseries.Panel()
        .title('Disk Throughput (read + / write -)')
        .with_target(query(
            f'rate(windows_physical_disk_read_bytes_total{{{HOST}}}[$__rate_interval])',
            'disk {{disk}} read'
        ))
        .with_target(query(
            f'-rate(windows_physical_disk_write_bytes_total{{{HOST}}}[$__rate_interval])',
            'disk {{disk}} write'
        ))
        .unit('Bps')
        .height(9)
        .span(12)
    )

    .with_panel(
        timeseries.Panel()
        .title('Disk Read Latency')
        .with_target(query(
            f'rate(windows_physical_disk_read_seconds_total{{{HOST}}}[$__rate_interval]) '
            f'/ rate(windows_physical_disk_reads_total{{{HOST}}}[$__rate_interval])',
            'disk {{disk}}'
        ))
        .unit('s')
        .min(0.0)
        .height(9)
        .span(12)
    )

    .with_panel(
        timeseries.Panel()
        .title('Disk Write Latency')
        .with_target(query(
            f'rate(windows_physical_disk_write_seconds_total{{{HOST}}}[$__rate_interval]) '
            f'/ rate(windows_physical_disk_writes_total{{{HOST}}}[$__rate_interval])',
            'disk {{disk}}'
        ))
        .unit('s')
        .min(0.0)
        .height(9)
        .span(12)
    )

    .with_panel(
        table.Panel()
        .title('Volumes')
        .with_target(instant_table(VOLUME_TABLE).ref_id('A'))
        .with_transformation(dashboard_model.DataTransformerConfig(
            id_val='groupingToMatrix',
            options={'rowField': 'volume', 'columnField': 'column', 'valueField': 'Value'},
        ))
        .with_transformation(dashboard_model.DataTransformerConfig(
            id_val='organize',
            options={
                'renameByName': {'volume\\column': 'Volume'},
                'indexByName': {name: i for i, name in enumerate(['volume\\column', *VOLUME_COLUMNS])},
            },
        ))
        .unit('bytes')
        .override_by_name('Used', [
            dashboard_model.DynamicConfigValue(id_val='unit', value='percent'),
            dashboard_model.DynamicConfigValue(id_val='decimals', value=1),
            dashboard_model.DynamicConfigValue(id_val='thresholds', value={
                'mode': 'absolute',
                'steps': [
                    {'color': 'green', 'value': None},
                    {'color': 'yellow', 'value': 80},
                    {'color': 'red', 'value': 90},
                ],
            }),
            dashboard_model.DynamicConfigValue(
                id_val='custom.cellOptions',
                value={'type': 'color-background', 'mode': 'basic'}
            ),
        ])
        .height(8)
        .span(16)
    )

    .with_panel(
        timeseries.Panel()
        .title('Disk Queue')
        .description('Requests waiting on each disk')
        .with_target(query(f'windows_physical_disk_requests_queued{{{HOST}}}', 'disk {{disk}}'))
        .min(0.0)
        .height(8)
        .span(8)
    )

    # === Network ===
    .with_row(dashboard.Row('Network'))

    .with_panel(
        timeseries.Panel()
        .title('Network Usage (transmit + / receive -)')
        .with_target(query(
            f'rate(windows_net_bytes_sent_total{{{NICS}}}[$__rate_interval])',
            '{{nic}} transmit'
        ))
        .with_target(query(
            f'-rate(windows_net_bytes_received_total{{{NICS}}}[$__rate_interval])',
            '{{nic}} receive'
        ))
        .unit('Bps')
        .height(9)
        .span(16)
    )

    .with_panel(
        timeseries.Panel()
        .title('Network Errors and Drops')
        .with_target(query(
            f'rate(windows_net_packets_received_errors_total{{{NICS}}}[$__rate_interval]) '
            f'+ rate(windows_net_packets_outbound_errors_total{{{NICS}}}[$__rate_interval])',
            '{{nic}} errors'
        ))
        .with_target(query(
            f'rate(windows_net_packets_received_discarded_total{{{NICS}}}[$__rate_interval]) '
            f'+ rate(windows_net_packets_outbound_discarded_total{{{NICS}}}[$__rate_interval])',
            '{{nic}} drops'
        ))
        .unit('pps')
        .min(0.0)
        .height(9)
        .span(8)
    )

    # === System ===
    .with_row(dashboard.Row('System'))

    .with_panel(
        timeseries.Panel()
        .title('Processes and Threads')
        .with_target(query(f'windows_system_processes{{{HOST}}}', 'processes'))
        .with_target(query(f'windows_system_threads{{{HOST}}}', 'threads'))
        .min(0.0)
        .height(8)
        .span(12)
    )

    .with_panel(
        table.Panel()
        .title('Stopped Services')
        .description('Automatic services that are not running, updaters stop on their own after checking')
        .with_target(instant_table(
            f'(windows_service_start_mode{{start_mode="auto", {HOST}}} == 1 '
            f'unless on(instance, service) windows_service_state{{state="running", {HOST}}} == 1) '
            f'* on(instance, service) group_left(display_name) group by (instance, service, display_name) (windows_service_info{{{HOST}}})'
        ))
        .with_transformation(
            dashboard_model.DataTransformerConfig(
                id_val='filterFieldsByName',
                options={'include': {'names': ['service', 'display_name']}}
            )
        )
        .with_transformation(
            dashboard_model.DataTransformerConfig(
                id_val='organize',
                options={'renameByName': {'service': 'Service', 'display_name': 'Name'}}
            )
        )
        .no_value('None')
        .height(8)
        .span(12)
    )
)

if __name__ == '__main__':
    print(JSONEncoder(sort_keys=True, indent=2).encode(builder.build()))
