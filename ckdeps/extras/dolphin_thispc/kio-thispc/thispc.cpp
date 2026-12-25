// SPDX-License-Identifier: GPL-2.0-or-later
// thispc:/ — lists the computer's drives (fixed, removable, network shares)
// plus the Network place. Opening a mounted entry redirects to the real folder. Patched Dolphin shows this URL as a drive grid; every
// other KIO app (file dialogs, Konqueror) gets this plain listing.

#include <KIO/WorkerBase>
#include <KLocalizedString>
#include <QCoreApplication>
#include <QUrl>

#include <Solid/Device>
#include <Solid/NetworkShare>
#include <Solid/OpticalDisc>
#include <Solid/Predicate>
#include <Solid/StorageAccess>
#include <Solid/StorageDrive>
#include <Solid/StorageVolume>

#include <sys/stat.h>

class KIOPluginForMetaData : public QObject
{
    Q_OBJECT
    Q_PLUGIN_METADATA(IID "org.kde.kio.worker.thispc" FILE "thispc.json")
};

namespace
{
// A Solid UDI like /org/freedesktop/UDisks2/block_devices/sda2 → "sda2"
QString nameForUdi(const QString &udi)
{
    QString n = udi.section(QLatin1Char('/'), -1);
    return n.isEmpty() ? QString::fromLatin1(QUrl::toPercentEncoding(udi)) : n;
}

// Same filter Dolphin's Places panel (KFilePlacesModel) uses, so the two always agree.
QList<Solid::Device> shownDevices()
{
    static const Solid::Predicate predicate = Solid::Predicate::fromString(QStringLiteral(
        "[[[[ StorageVolume.ignored == false AND [ StorageVolume.usage == 'FileSystem' OR StorageVolume.usage == 'Encrypted' ]]"
        " OR [ IS StorageAccess AND StorageDrive.driveType == 'Floppy' ]] OR OpticalDisc.availableContent & 'Audio' ]"
        " OR StorageAccess.ignored == false ]"));
    QList<Solid::Device> out;
    const auto all = Solid::Device::listFromQuery(predicate);
    for (const Solid::Device &dev : all) {
        if (dev.is<Solid::StorageAccess>()) {
            out << dev;
        }
    }
    return out;
}
}

class ThisPcWorker : public KIO::WorkerBase
{
public:
    ThisPcWorker(const QByteArray &pool, const QByteArray &app)
        : KIO::WorkerBase("thispc", pool, app)
    {
    }

    KIO::WorkerResult stat(const QUrl &url) override
    {
        const QString child = childName(url);
        if (child.isEmpty()) {
            KIO::UDSEntry e;
            e.fastInsert(KIO::UDSEntry::UDS_NAME, QStringLiteral("."));
            e.fastInsert(KIO::UDSEntry::UDS_DISPLAY_NAME, i18n("This PC"));
            e.fastInsert(KIO::UDSEntry::UDS_ICON_NAME, QStringLiteral("computer"));
            e.fastInsert(KIO::UDSEntry::UDS_FILE_TYPE, S_IFDIR);
            e.fastInsert(KIO::UDSEntry::UDS_ACCESS, 0500);
            e.fastInsert(KIO::UDSEntry::UDS_MIME_TYPE, QStringLiteral("inode/directory"));
            statEntry(e);
            return KIO::WorkerResult::pass();
        }
        return redirectChild(child, url);
    }

    KIO::WorkerResult listDir(const QUrl &url) override
    {
        const QString child = childName(url);
        if (!child.isEmpty()) {
            return redirectChild(child, url);
        }
        KIO::UDSEntryList list;
        for (const Solid::Device &dev : shownDevices()) {
            list << entryFor(dev);
        }
        KIO::UDSEntry net;
        net.fastInsert(KIO::UDSEntry::UDS_NAME, QStringLiteral("network"));
        net.fastInsert(KIO::UDSEntry::UDS_DISPLAY_NAME, i18n("Network"));
        net.fastInsert(KIO::UDSEntry::UDS_ICON_NAME, QStringLiteral("folder-network"));
        net.fastInsert(KIO::UDSEntry::UDS_FILE_TYPE, S_IFDIR);
        net.fastInsert(KIO::UDSEntry::UDS_ACCESS, 0500);
        net.fastInsert(KIO::UDSEntry::UDS_MIME_TYPE, QStringLiteral("inode/directory"));
        net.fastInsert(KIO::UDSEntry::UDS_TARGET_URL, QStringLiteral("remote:/"));
        list << net;
        listEntries(list);
        return KIO::WorkerResult::pass();
    }

private:
    static QString childName(const QUrl &url)
    {
        QString p = url.path();
        while (p.startsWith(QLatin1Char('/'))) {
            p.remove(0, 1);
        }
        return p.section(QLatin1Char('/'), 0, 0);
    }

    static QString restPath(const QUrl &url)
    {
        QString p = url.path();
        while (p.startsWith(QLatin1Char('/'))) {
            p.remove(0, 1);
        }
        const int slash = p.indexOf(QLatin1Char('/'));
        return slash < 0 ? QString() : p.mid(slash);
    }

    KIO::UDSEntry entryFor(const Solid::Device &dev)
    {
        KIO::UDSEntry e;
        const auto *access = dev.as<Solid::StorageAccess>();
        e.fastInsert(KIO::UDSEntry::UDS_NAME, nameForUdi(dev.udi()));
        e.fastInsert(KIO::UDSEntry::UDS_DISPLAY_NAME, dev.displayName().isEmpty() ? dev.description() : dev.displayName());
        e.fastInsert(KIO::UDSEntry::UDS_ICON_NAME, dev.icon());
        e.fastInsert(KIO::UDSEntry::UDS_FILE_TYPE, S_IFDIR);
        e.fastInsert(KIO::UDSEntry::UDS_ACCESS, 0500);
        e.fastInsert(KIO::UDSEntry::UDS_MIME_TYPE, QStringLiteral("inode/directory"));
        if (access->isAccessible() && !access->filePath().isEmpty()) {
            e.fastInsert(KIO::UDSEntry::UDS_LOCAL_PATH, access->filePath());
            e.fastInsert(KIO::UDSEntry::UDS_TARGET_URL, QUrl::fromLocalFile(access->filePath()).toString());
        }
        return e;
    }

    // Opening thispc:/<name>[/rest]: mount the device when needed, then send
    // the client to the real folder.
    KIO::WorkerResult redirectChild(const QString &child, const QUrl &url)
    {
        if (child == QLatin1String("network")) {
            QUrl target(QStringLiteral("remote:/"));
            target.setPath(target.path() + restPath(url));
            redirection(target);
            return KIO::WorkerResult::pass();
        }
        for (const Solid::Device &dev : shownDevices()) {
            if (nameForUdi(dev.udi()) != child) {
                continue;
            }
            const auto *access = dev.as<Solid::StorageAccess>();
            // Never mount from here: clients stat/list entries on their own (item
            // counts, previews), which would mount every drive just by showing
            // the list. Dolphin's This PC page mounts through the Places model.
            if (!access->isAccessible() || access->filePath().isEmpty()) {
                return KIO::WorkerResult::fail(KIO::ERR_CANNOT_ENTER_DIRECTORY,
                                               i18n("%1 is not mounted. Mount it from the Places panel first.", dev.displayName()));
            }
            redirection(QUrl::fromLocalFile(access->filePath() + restPath(url)));
            return KIO::WorkerResult::pass();
        }
        return KIO::WorkerResult::fail(KIO::ERR_DOES_NOT_EXIST, url.toDisplayString());
    }
};

extern "C" Q_DECL_EXPORT int kdemain(int argc, char **argv)
{
    QCoreApplication app(argc, argv);
    app.setApplicationName(QStringLiteral("kio_thispc"));
    if (argc != 4) {
        return -1;
    }
    ThisPcWorker worker(argv[2], argv[3]);
    worker.dispatchLoop();
    return 0;
}

#include "thispc.moc"
